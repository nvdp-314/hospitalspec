"""Agent 3: SDLC Recommender (RAG + Gemini).

Step 1  retrieve guidance from the sdlc_criteria collection.
Step 2  Gemini reads the scope, project context, analysed requirements and the
        guide, picks the SDLC model and a runner-up, and justifies the choice.
"""
from agents.base_agent import BaseAgent
from agents.formatting import (context_text, issues_text, requirement_summary,
                               requirements_text, scope_text)
from agents.schemas import SDLCChoice
from config import (SDLC_COLLECTION, SDLC_MAX_CHUNKS, SDLC_MODELS,
                    SDLC_TOP_K_PER_QUERY)
from vectorstore.retriever import format_chunks, retrieve


class SDLCRecommender(BaseAgent):
    name = "Agent 3 (SDLC Recommender)"

    def run(self, scope: dict, requirements: list[dict], conflicts: list[dict],
            gaps_found: list[dict], feedback: dict | None = None) -> dict:
        chunks = retrieve(SDLC_COLLECTION, self._queries(scope), SDLC_TOP_K_PER_QUERY, SDLC_MAX_CHUNKS)
        choice = self.call_llm(self.load_prompt(
            "sdlc_recommendation.md",
            scope=scope_text(scope),
            project_context=context_text(scope),
            summary=requirement_summary(requirements, conflicts, gaps_found),
            requirements=requirements_text(requirements, with_analysis=True),
            issues=issues_text(conflicts, gaps_found),
            guide=format_chunks(chunks),
            models=", ".join(SDLC_MODELS),
            feedback=self.feedback_block(feedback),
        ), SDLCChoice)

        valid_ids = {c["id"] for c in chunks}
        return {
            "recommended": choice.recommended,
            "runner_up": choice.runner_up,
            "justification": choice.justification,
            "runner_up_reason": choice.runner_up_reason,
            "source_ids": [s for s in choice.source_ids if s in valid_ids],
            "retrieved_chunks": chunks,
        }

    @staticmethod
    def _queries(scope: dict) -> list[str]:
        name = scope.get("software_name") or "hospital software"
        return [
            f"SDLC model for {name}",
            "safety critical regulated software verification traceability",
            "changing requirements frequent user feedback iterative delivery",
            "high risk uncertain technology risk analysis",
        ]
