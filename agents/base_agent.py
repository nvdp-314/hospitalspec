"""Shared base class for all four agents.

Handles three things every agent needs:
  1. loading a prompt template from prompts/ and filling in $placeholders,
  2. calling Gemini in JSON mode,
  3. retrying: exponential backoff on rate limits and server errors, and a
     re-ask (with the error attached) when the JSON doesn't match the schema.
"""
import json
import logging
import random
import re
import time
from string import Template
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

from config import (GEMINI_API_KEY, GEMINI_MODEL, LLM_MAX_RETRIES,
                    LLM_TEMPERATURE, PROMPTS_DIR)

log = logging.getLogger("hospitalspec")
T = TypeVar("T", bound=BaseModel)

RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class AgentError(Exception):
    """Raised when an agent cannot produce a valid result after its retries."""

    def __init__(self, agent: str, message: str):
        super().__init__(f"{agent}: {message}")
        self.agent = agent
        self.message = message


class BaseAgent:
    name = "Agent"

    def __init__(self, client=None):
        self._client = client
        self.calls = 0  # LLM calls made by this agent instance (shown in the report)

    # ------------------------------------------------------------ client
    @property
    def client(self):
        if self._client is None:
            if not GEMINI_API_KEY:
                raise AgentError(self.name, "GEMINI_API_KEY is not set. Copy .env.example to .env "
                                            "and add your key from Google AI Studio.")
            from google import genai
            from google.genai import types
            # JSON mode (response_mime_type) is only available on the v1beta API,
            # and recent SDK versions default to v1, so set it explicitly.
            self._client = genai.Client(
                api_key=GEMINI_API_KEY,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
        return self._client

    # ------------------------------------------------------------ prompts
    @staticmethod
    def load_prompt(filename: str, **values) -> str:
        template = Template((PROMPTS_DIR / filename).read_text(encoding="utf-8"))
        return template.safe_substitute(**{k: str(v) for k, v in values.items()})

    @staticmethod
    def feedback_block(feedback: dict | None) -> str:
        """Validator feedback for a correction round, or an empty string."""
        if not feedback:
            return ""
        lines = ["", "## " + feedback.get("title", "Feedback from the validator (correction round)"),
                 feedback.get("message", "")]
        for detail in feedback.get("details", []):
            lines.append(f"- {detail}")
        lines.append("Fix these problems in your new answer. Keep everything else that was correct.")
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------ LLM call
    def call_llm(self, prompt: str, schema: Type[T], temperature: float | None = None) -> T:
        """Call Gemini and return a validated `schema` instance, or raise AgentError."""
        from google.genai import types

        schema_json = json.dumps(schema.model_json_schema(), indent=1)
        base_prompt = (f"{prompt}\n\n## Output format\n"
                       f"Return ONLY a JSON object that matches this JSON schema:\n{schema_json}")
        current_prompt = base_prompt
        config = types.GenerateContentConfig(
            temperature=LLM_TEMPERATURE if temperature is None else temperature,
            response_mime_type="application/json",
        )
        last_error = "unknown error"

        import httpx
        from google.genai import errors

        for attempt in range(1, LLM_MAX_RETRIES + 1):
            client = self.client  # raises AgentError if the key is missing
            self.calls += 1
            try:
                response = client.models.generate_content(
                    model=GEMINI_MODEL, contents=current_prompt, config=config)
            except errors.APIError as exc:
                # The API answered with an error code
                last_error = f"API error ({exc.code}): {exc}"
                if exc.code not in RETRYABLE_STATUS:
                    raise AgentError(self.name, last_error) from exc  # bad key, bad model name...
                wait = min(60.0, 2 ** attempt * 2) + random.uniform(0, 1)
                if exc.code == 429:
                    text = str(exc)
                    if "PerDay" in text:  # daily quota: retrying today is pointless
                        raise AgentError(self.name, "Gemini daily free-tier quota used up. Wait until it "
                                         "resets, use another key, or set GEMINI_MODEL to a model with "
                                         "quota left (e.g. gemini-3.5-flash-lite).") from exc
                    # Honour the server's retryDelay (e.g. '37s'); fall back to 15s.
                    m = re.search(r"retryDelay'?\"?:\s*'?\"?(\d+(?:\.\d+)?)s", text)
                    wait = max(wait, float(m.group(1)) + 1 if m else 15.0)
                self._wait(attempt, last_error, wait)
                continue
            except (httpx.TransportError, ConnectionError, TimeoutError) as exc:
                # Could not reach the API at all
                last_error = f"network error ({type(exc).__name__}): {exc}"
                if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                    raise AgentError(self.name, last_error + ". Python cannot verify SSL certificates; "
                                     "see Troubleshooting in the README.") from exc
                self._wait(attempt, last_error, min(30.0, 2 ** attempt * 2))
                continue
            except Exception as exc:
                # Anything else is a bug or a setup problem: retrying won't help, so show it now
                log.exception("%s: unexpected error calling Gemini", self.name)
                raise AgentError(self.name, f"unexpected error ({type(exc).__name__}): {exc}") from exc

            try:
                raw = response.text or ""
                return schema.model_validate(json.loads(_strip_fences(raw)))
            except (ValueError, ValidationError) as exc:  # includes JSONDecodeError and blocked responses
                last_error = f"invalid JSON output: {str(exc)[:600]}"
                log.warning("%s attempt %d returned invalid JSON; re-asking", self.name, attempt)
                current_prompt = (base_prompt + "\n\nYour previous answer was rejected because:\n"
                                  f"{str(exc)[:800]}\nReturn corrected JSON only.")

        raise AgentError(self.name, f"failed after {LLM_MAX_RETRIES} attempts. Last error: {last_error}")

    def _wait(self, attempt: int, error: str, seconds: float) -> None:
        if attempt >= LLM_MAX_RETRIES:
            return  # no point sleeping after the last attempt
        log.warning("%s attempt %d failed: %s. Retrying in %.0fs", self.name, attempt, error[:300], seconds)
        time.sleep(seconds)


def _strip_fences(text: str) -> str:
    """Remove ```json fences in case the model adds them despite JSON mode."""
    text = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    return match.group(1) if match else text
