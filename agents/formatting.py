"""Small helpers that turn the shared context into prompt-friendly text.

Agents 3 and 4 both need the same summaries, so they live here.
"""
import json
from collections import Counter


def scope_text(scope: dict) -> str:
    keep = {k: scope.get(k) for k in ("software_name", "summary", "stakeholders", "key_entities", "assumptions")}
    return json.dumps(keep, indent=1, ensure_ascii=False)


def context_text(scope: dict) -> str:
    context = scope.get("project_context") or {}
    lines = []
    for key, item in context.items():
        lines.append(f"- {key}: {item.get('value')}")
    return "\n".join(lines) or "(none given by the user)"


def requirements_text(requirements: list[dict], with_analysis: bool = False) -> str:
    lines = []
    for r in requirements:
        line = f"- {r['id']} [{r['type']}, {r.get('category', '')}]"
        if with_analysis and r.get("priority"):
            line += f" [{r['priority']}, {r.get('quality_attribute', '')}]"
        lines.append(f"{line}: {r['text']}")
    return "\n".join(lines) or "(none)"


def requirement_summary(requirements: list[dict], conflicts: list[dict], gaps: list[dict]) -> str:
    types = Counter(r["type"] for r in requirements)
    priorities = Counter(r.get("priority") or "unprioritised" for r in requirements)
    severities = Counter(c.get("severity", "?") for c in conflicts)
    kinds = Counter(c.get("kind", "?") for c in conflicts)
    must_safety = [r["id"] for r in requirements
                   if r.get("priority") == "Must" and r["type"] in ("security", "compliance")]
    return "\n".join([
        f"- Total requirements: {len(requirements)}",
        f"- By type: {dict(types)}",
        f"- By priority: {dict(priorities)}",
        f"- Must-have security/compliance requirements: {len(must_safety)} {must_safety}",
        f"- Conflicts/ambiguities: {len(conflicts)} (by kind {dict(kinds)}, by severity {dict(severities)})",
        f"- Gaps: {len(gaps)}",
    ])


def issues_text(conflicts: list[dict], gaps: list[dict]) -> str:
    lines = [f"- {c.get('kind', '')} ({c.get('severity', '')}) {', '.join(c.get('requirement_ids', []))}: "
             f"{c.get('description', '')}" for c in conflicts]
    lines += [f"- gap ({g.get('severity', '')}): {g.get('description', '')}" for g in gaps]
    return "\n".join(lines) or "(none)"
