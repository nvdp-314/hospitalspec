"""Pydantic schemas for every LLM output.

base_agent.py shows the JSON schema to Gemini and validates the reply
against it. If validation fails, the agent retries with the error message,
so the rest of the code can trust these shapes.

The 'before' validators normalise small variations ("Must have" -> "Must",
"Non Functional" -> "non-functional") instead of failing on them.
"""
from typing import List

from pydantic import BaseModel, Field, field_validator, model_validator

from config import SDLC_MODELS

# ------------------------------------------------------------------ Agent 1


class Scope(BaseModel):
    in_scope: bool
    out_of_scope_message: str = ""
    software_name: str = ""
    summary: str = ""
    stakeholders: List[str] = []
    key_entities: List[str] = []
    assumptions: List[str] = []
    search_queries: List[str] = []

    @model_validator(mode="after")
    def _in_scope_needs_fields(self):
        if self.in_scope:
            if len([q for q in self.search_queries if q.strip()]) < 3:
                raise ValueError("exactly 3 search_queries are required when in_scope is true")
        return self


_TYPE_MAP = {
    "functional": "functional", "fr": "functional",
    "non-functional": "non-functional", "nonfunctional": "non-functional",
    "non functional": "non-functional", "nfr": "non-functional",
    "security": "security", "sec": "security",
    "compliance": "compliance", "regulatory": "compliance", "cr": "compliance",
}


class Requirement(BaseModel):
    id: str
    type: str = Field(description="functional | non-functional | security | compliance")
    text: str
    category: str
    reasoning: str
    source_ids: List[str] = []

    @field_validator("type", mode="before")
    @classmethod
    def _norm_type(cls, v):
        key = str(v).strip().lower().replace("_", "-")
        return _TYPE_MAP.get(key, key)

    @field_validator("id", mode="before")
    @classmethod
    def _norm_id(cls, v):
        return str(v).strip().upper()

    @field_validator("source_ids", mode="before")
    @classmethod
    def _norm_sources(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            v = [v]
        return [str(s).strip().strip("[]") for s in v if str(s).strip()]


class RequirementList(BaseModel):
    requirements: List[Requirement]

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.requirements:
            raise ValueError("requirements must not be empty")
        return self


# ------------------------------------------------------------------ Agent 2

_PRIORITY_MAP = {
    "must": "Must", "must have": "Must", "m": "Must",
    "should": "Should", "should have": "Should", "s": "Should",
    "could": "Could", "could have": "Could", "c": "Could",
    "won't": "Won't", "wont": "Won't", "won't have": "Won't", "will not": "Won't", "w": "Won't",
}


class RequirementAnalysis(BaseModel):
    id: str
    priority: str = Field(description="Must | Should | Could | Won't")
    priority_rationale: str
    quality_attribute: str

    @field_validator("priority", mode="before")
    @classmethod
    def _norm_priority(cls, v):
        key = str(v).strip().lower().replace("’", "'").replace("-", " ")
        return _PRIORITY_MAP.get(key, str(v).strip())

    @field_validator("id", mode="before")
    @classmethod
    def _norm_id(cls, v):
        return str(v).strip().upper()


class Conflict(BaseModel):
    kind: str = Field(description="conflict | ambiguity")
    requirement_ids: List[str]
    description: str
    severity: str = Field(description="high | medium | low")
    resolution: str

    @field_validator("kind", "severity", mode="before")
    @classmethod
    def _lower(cls, v):
        return str(v).strip().lower()


class Gap(BaseModel):
    description: str
    severity: str = Field(description="high | medium | low")
    suggested_requirement: str

    @field_validator("severity", mode="before")
    @classmethod
    def _lower(cls, v):
        return str(v).strip().lower()


class AnalysisResult(BaseModel):
    analysis: List[RequirementAnalysis]
    conflicts: List[Conflict] = []
    gaps: List[Gap] = []


# ------------------------------------------------------------------ Agent 3

_MODEL_ALIASES = {m.lower(): m for m in SDLC_MODELS}
_MODEL_ALIASES.update({"incremental": "Incremental / Iterative", "iterative": "Incremental / Iterative",
                       "v model": "V-Model", "prototyping": "Prototype", "prototype model": "Prototype",
                       "spiral model": "Spiral", "waterfall model": "Waterfall"})


class SDLCChoice(BaseModel):
    recommended: str = Field(description="one of: " + ", ".join(SDLC_MODELS))
    runner_up: str = Field(description="a different one of: " + ", ".join(SDLC_MODELS))
    justification: str
    runner_up_reason: str
    source_ids: List[str] = []

    @field_validator("recommended", "runner_up", mode="before")
    @classmethod
    def _norm_model(cls, v):
        key = str(v).strip()
        model = _MODEL_ALIASES.get(key.lower(), key)
        if model not in SDLC_MODELS:
            raise ValueError(f"'{key}' is not one of {SDLC_MODELS}")
        return model

    @model_validator(mode="after")
    def _different(self):
        if self.recommended == self.runner_up:
            raise ValueError("runner_up must be a different model from recommended")
        return self


# ------------------------------------------------------------------ Agent 4


class ConsistencyCheck(BaseModel):
    consistent: bool
    explanation: str
    issues: List[str] = []
