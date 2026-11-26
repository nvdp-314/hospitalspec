"""Agent 1: Requirement Extractor (RAG).

Step 1  understand the one-line input -> structured scope, project context
        (only what the user gave; nothing is assumed) and 3 search queries chosen by the LLM.
Step 2  retrieve passages for those queries from the hospital_docs collection.
Step 3  generate requirements grounded in the passages, each citing chunk ids.

In a correction round the validator sends back the ids of unsupported
requirements. The agent then keeps its scope, runs extra searches using the
text of those requirements (to find support if it exists), and regenerates.
"""
import json

from agents.base_agent import AgentError, BaseAgent
from agents.schemas import RequirementList, Scope
from config import (HOSPITAL_COLLECTION, HOSPITAL_MAX_CHUNKS,
                    HOSPITAL_TOP_K_PER_QUERY)
from vectorstore.retriever import format_chunks, retrieve

EXTRA_CHUNKS_IN_CORRECTION = 6


class RequirementExtractor(BaseAgent):
    name = "Agent 1 (Requirement Extractor)"

    def run(self, description: str, user_context: dict | None = None,
            feedback: dict | None = None, previous: dict | None = None) -> dict:
        user_context = {k: v for k, v in (user_context or {}).items() if v}

        if feedback and previous:
            scope = previous["scope"]
            chunks = self._correction_chunks(previous["retrieved_chunks"], feedback)
        else:
            scope = self._understand(description, user_context)
            if not scope["in_scope"]:
                return {"scope": scope, "retrieved_chunks": [], "requirements": []}
            chunks = retrieve(HOSPITAL_COLLECTION, scope["search_queries"][:3],
                              HOSPITAL_TOP_K_PER_QUERY, HOSPITAL_MAX_CHUNKS)
            if not chunks:
                raise AgentError(self.name, "no document passages were retrieved. "
                                            "Run `python -m vectorstore.ingest` first.")

        prompt = self.load_prompt(
            "extractor_generate.md",
            scope=json.dumps({k: v for k, v in scope.items() if k != "out_of_scope_message"},
                             indent=1, ensure_ascii=False),
            chunks=format_chunks(chunks),
            feedback=self.feedback_block(feedback),
        )
        result = self.call_llm(prompt, RequirementList)
        return {
            "scope": scope,
            "retrieved_chunks": chunks,
            "requirements": [r.model_dump() for r in result.requirements],
        }

    # ------------------------------------------------------------ step 1
    def _understand(self, description: str, user_context: dict) -> dict:
        if user_context:
            context_lines = "\n".join(f"- {k}: {v}" for k, v in user_context.items())
        else:
            context_lines = "(none given)"

        prompt = self.load_prompt("extractor_scope.md", description=description, user_context=context_lines)
        scope = self.call_llm(prompt, Scope)

        data = scope.model_dump()
        # Only what the user gave; team size, timeline etc. are never assumed.
        data["project_context"] = {k: {"value": v, "assumed": False} for k, v in user_context.items()}
        data["search_queries"] = [q for q in data["search_queries"] if q.strip()][:3]
        return data

    # ------------------------------------------------------------ correction
    def _correction_chunks(self, previous_chunks: list[dict], feedback: dict) -> list[dict]:
        """Previous passages plus extra ones found by searching with the unsupported requirements."""
        queries = feedback.get("search_texts", [])[:6]
        extra = retrieve(HOSPITAL_COLLECTION, queries, 2, EXTRA_CHUNKS_IN_CORRECTION) if queries else []
        known = {c["id"] for c in previous_chunks}
        return previous_chunks + [c for c in extra if c["id"] not in known]
