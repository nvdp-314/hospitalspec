"""Agent 2: Requirement Analyst.

One LLM pass that (1) prioritises every requirement with MoSCoW, (2) tags
its ISO/IEC 25010 quality attribute, and (3) finds conflicts, ambiguities
and gaps. The output is merged back into Agent 1's requirement list.
"""
from agents.base_agent import BaseAgent
from agents.formatting import requirements_text, scope_text
from agents.schemas import AnalysisResult
from config import QUALITY_ATTRIBUTES

BASE_FIELDS = ("id", "type", "text", "category", "reasoning", "source_ids")


class RequirementAnalyst(BaseAgent):
    name = "Agent 2 (Requirement Analyst)"

    def run(self, scope: dict, requirements: list[dict], feedback: dict | None = None) -> dict:
        base = [{k: r[k] for k in BASE_FIELDS if k in r} for r in requirements]
        prompt = self.load_prompt(
            "analyst.md",
            scope=scope_text(scope),
            requirements=requirements_text(base),
            quality_attributes=", ".join(QUALITY_ATTRIBUTES),
            feedback=self.feedback_block(feedback),
        )
        result = self.call_llm(prompt, AnalysisResult)

        by_id = {a.id: a for a in result.analysis}
        enriched = []
        for r in base:
            a = by_id.get(r["id"])
            enriched.append({
                **r,
                "priority": a.priority if a else None,
                "priority_rationale": a.priority_rationale if a else "",
                "quality_attribute": a.quality_attribute if a else None,
            })
        known_ids = {r["id"] for r in base}
        conflicts = []
        for c in result.conflicts:
            item = c.model_dump()
            item["requirement_ids"] = [i.strip().upper() for i in item["requirement_ids"]
                                       if i.strip().upper() in known_ids]
            conflicts.append(item)
        return {
            "requirements": enriched,
            "conflicts": conflicts,
            "gaps": [g.model_dump() for g in result.gaps],
        }
