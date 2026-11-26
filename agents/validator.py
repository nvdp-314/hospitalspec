"""Agent 4: Validator.

Mostly deterministic checks (cheap, repeatable, no LLM):
  - requirements exist, IDs are unique, types are valid
  - every cited id was really retrieved
  - (warning only) the grounding rate:
    the share of requirements whose cited passage is close in meaning to the
    requirement (MiniLM cosine similarity >= SUPPORT_THRESHOLD)
  - every requirement has a MoSCoW priority and a quality attribute
  - every Must-have has a rationale
  - all four requirement types present (warning only)
  - SDLC output is complete (a valid model and runner-up)
One LLM check: is the SDLC recommendation consistent with the analysis?

If something important fails, it tells the coordinator which agent should
redo its work (1 = citations/structure, 2 = analysis, 3 = SDLC consistency) and what
to fix. The coordinator allows one correction round.
"""
from collections import Counter

import numpy as np

from agents.base_agent import BaseAgent
from agents.formatting import (context_text, issues_text, requirement_summary,
                               requirements_text, scope_text)
from agents.schemas import ConsistencyCheck
from config import (GROUNDING_TARGET, MOSCOW, REQUIREMENT_TYPES, SDLC_MODELS,
                    SUPPORT_THRESHOLD)
from vectorstore.embeddings import embed


class Validator(BaseAgent):
    name = "Agent 4 (Validator)"

    def run(self, ctx: dict) -> dict:
        reqs = ctx["requirements"]
        chunks = {c["id"]: c for c in ctx["retrieved_chunks"]}
        sdlc = ctx["sdlc"]
        checks = []

        def check(name, passed, detail, level="error"):
            checks.append({"name": name, "passed": bool(passed), "detail": detail, "level": level})

        # ---------------------------------------------------- structure
        ids = [r["id"] for r in reqs]
        duplicates = sorted(i for i, n in Counter(ids).items() if n > 1)
        bad_types = [r["id"] for r in reqs if r["type"] not in REQUIREMENT_TYPES]
        check("Requirements produced", len(reqs) > 0, f"{len(reqs)} requirements")
        check("No duplicate IDs", not duplicates, f"duplicates: {duplicates}" if duplicates else "all IDs unique")
        check("Valid requirement types", not bad_types,
              f"invalid type on {bad_types}" if bad_types else "all types valid")

        # ---------------------------------------------------- grounding
        invalid_citations = {r["id"]: [s for s in r.get("source_ids", []) if s not in chunks]
                             for r in reqs}
        invalid_citations = {k: v for k, v in invalid_citations.items() if v}
        check("All cited chunks were actually retrieved", not invalid_citations,
              f"unknown ids: {invalid_citations}" if invalid_citations else "all citations exist")

        support = self._support(reqs, chunks)
        supported = [i for i, s in support.items() if s["status"] == "supported"]
        grounding_rate = round(len(supported) / len(reqs), 3) if reqs else 0.0
        not_supported = [i for i, s in support.items() if s["status"] != "supported"]
        check(f"Grounding rate at least {GROUNDING_TARGET:.0%}", grounding_rate >= GROUNDING_TARGET,
              f"{grounding_rate:.0%} ({len(supported)}/{len(reqs)}); "
              f"weak or unsupported: {not_supported or 'none'}", level="warning")

        # ---------------------------------------------------- analysis
        missing_analysis = [r["id"] for r in reqs
                            if r.get("priority") not in MOSCOW or not r.get("quality_attribute")]
        must_no_rationale = [r["id"] for r in reqs
                             if r.get("priority") == "Must" and not (r.get("priority_rationale") or "").strip()]
        check("Every requirement prioritised and tagged", not missing_analysis,
              f"missing priority or quality attribute: {missing_analysis}" if missing_analysis else "all done")
        check("Every Must-have has a rationale", not must_no_rationale,
              f"missing rationale: {must_no_rationale}" if must_no_rationale else "all Must-haves justified")
        missing_types = [t for t in REQUIREMENT_TYPES if t not in {r["type"] for r in reqs}]
        check("All four requirement types present", not missing_types,
              f"missing: {missing_types}" if missing_types else "functional, non-functional, security, compliance",
              level="warning")

        # ---------------------------------------------------- SDLC
        sdlc_ok = (sdlc.get("recommended") in SDLC_MODELS and sdlc.get("runner_up") in SDLC_MODELS
                   and bool((sdlc.get("justification") or "").strip()))
        check("SDLC recommendation complete", sdlc_ok,
              f"recommended {sdlc.get('recommended')}, runner-up {sdlc.get('runner_up')}")

        consistency = self._consistency(ctx)
        check("SDLC recommendation consistent with analysis (LLM check)",
              consistency.consistent, consistency.explanation)

        # ---------------------------------------------------- verdict + correction
        errors = [c for c in checks if not c["passed"] and c["level"] == "error"]
        warnings = [c for c in checks if not c["passed"] and c["level"] == "warning"]
        verdict = "fail" if errors else ("pass with warnings" if warnings else "pass")

        target, reason, feedback = None, "", None
        if invalid_citations or duplicates or bad_types:
            target, reason = 1, "citation or structure problems in the requirements"
            details = []
            for rid, bad in invalid_citations.items():
                details.append(f"{rid} cites ids that were not in the passages: {bad}. Use only listed ids.")
            if duplicates:
                details.append(f"Duplicate ids {duplicates}: give every requirement a unique id.")
            if bad_types:
                details.append(f"Invalid type on {bad_types}: use functional, non-functional, security or compliance.")
            feedback = {"message": "Some requirements have structural or citation problems.",
                        "details": details}
        elif missing_analysis or must_no_rationale:
            target, reason = 2, "requirements missing priority, quality attribute or rationale"
            feedback = {"message": "Some requirements were not fully analysed.",
                        "details": [f"Give a priority, rationale and quality attribute for {i}."
                                    for i in sorted(set(missing_analysis + must_no_rationale))]}
        elif not consistency.consistent:
            target, reason = 3, "SDLC justification inconsistent with the analysis"
            feedback = {"message": "The validator found these inconsistencies in your justification:",
                        "details": consistency.issues or [consistency.explanation]}

        return {
            "validation": {
                "grounding_rate": grounding_rate,
                "support_threshold": SUPPORT_THRESHOLD,
                "checks": checks,
                "checks_passed": sum(c["passed"] for c in checks),
                "checks_total": len(checks),
                "warnings": [c["name"] for c in warnings],
                "verdict": verdict,
                "consistency": consistency.model_dump(),
                "issues": [f"{c['name']}: {c['detail']}" for c in errors + warnings] + consistency.issues,
                "needs_correction": target is not None,
                "correction_target": target,
                "correction_reason": reason,
                "correction_feedback": feedback,
            },
            "support": support,
        }

    # ---------------------------------------------------- helpers
    @staticmethod
    def _support(reqs: list[dict], chunks: dict) -> dict:
        """Similarity between each requirement and its best valid cited chunk."""
        result, chunk_vecs = {}, {}
        cited = sorted({s for r in reqs for s in r.get("source_ids", []) if s in chunks})
        if reqs:
            req_vecs = embed([r["text"] for r in reqs])
            chunk_vecs = dict(zip(cited, embed([chunks[c]["text"] for c in cited]))) if cited else {}
        for i, r in enumerate(reqs):
            valid = [s for s in r.get("source_ids", []) if s in chunk_vecs]
            if not valid:
                result[r["id"]] = {"status": "unsupported", "best_score": 0.0, "best_source": None}
                continue
            scores = {s: float(np.dot(req_vecs[i], chunk_vecs[s])) for s in valid}
            best = max(scores, key=scores.get)
            status = "supported" if scores[best] >= SUPPORT_THRESHOLD else "weak"
            result[r["id"]] = {"status": status, "best_score": round(scores[best], 3), "best_source": best}
        return result

    def _consistency(self, ctx: dict) -> ConsistencyCheck:
        sdlc, scope = ctx["sdlc"], ctx["scope"]
        prompt = self.load_prompt(
            "validator_consistency.md",
            scope=scope_text(scope),
            project_context=context_text(scope),
            summary=requirement_summary(ctx["requirements"], ctx.get("conflicts", []), ctx.get("gaps", [])),
            requirements=requirements_text(ctx["requirements"], with_analysis=True),
            issues=issues_text(ctx.get("conflicts", []), ctx.get("gaps", [])),
            recommended=sdlc["recommended"],
            runner_up=sdlc["runner_up"],
            justification=sdlc["justification"],
        )
        return self.call_llm(prompt, ConsistencyCheck)
