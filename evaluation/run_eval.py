"""Run every test input through the pipeline and write a results table.

From the project root:
    python -m evaluation.run_eval              # uses cached runs where available
    python -m evaluation.run_eval --fresh      # ignore the cache and re-run everything
    python -m evaluation.run_eval --only "AI triage"

Finished runs are cached in evaluation/cache/ (keyed on input + context),
so a re-run after a failure or rate limit only does the missing ones.
Results go to evaluation/results.md and evaluation/results.csv.
"""
import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

from orchestrator.pipeline import Pipeline

HERE = Path(__file__).resolve().parent
CACHE_DIR = HERE / "cache"
PAUSE_SECONDS = 20  # space runs out to stay under the free-tier per-minute limit


def cache_key(case: dict) -> str:
    raw = json.dumps({"d": case["description"], "c": case.get("context", {})}, sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def summarise(case: dict, ctx: dict) -> dict:
    row = {"name": case["name"], "input": case["description"],
           "context": "; ".join(f"{k}={v}" for k, v in case.get("context", {}).items()) or "(none given)",
           "status": ctx["status"]}
    if ctx["status"] != "complete":
        row.update(error=ctx.get("error") or ctx.get("scope", {}).get("out_of_scope_message", ""))
        return row
    sdlc, val = ctx["sdlc"], ctx["validation"]
    row.update(
        requirements=len(ctx["requirements"]),
        grounding=f"{val['grounding_rate']:.0%}",
        conflicts=len(ctx["conflicts"]),
        correction="yes" if ctx["correction"]["ran"] else "no",
        sdlc=sdlc["recommended"],
        runner_up=sdlc["runner_up"],
        verdict=val["verdict"],
        expected=" / ".join(case.get("expected", [])),
        matches_expectation="yes" if sdlc["recommended"] in case.get("expected", []) else "no",
        run_id=ctx["run_id"],
    )
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="ignore cached runs")
    parser.add_argument("--only", help="run a single case by name")
    args = parser.parse_args()

    cases = json.loads((HERE / "test_inputs.json").read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["name"] == args.only]
    CACHE_DIR.mkdir(exist_ok=True)
    pipeline = Pipeline()
    rows, did_call = [], False

    for i, case in enumerate(cases, 1):
        path = CACHE_DIR / f"{cache_key(case)}.json"
        if path.exists() and not args.fresh:
            ctx = json.loads(path.read_text(encoding="utf-8"))
            print(f"[{i}/{len(cases)}] {case['name']}: cached")
        else:
            if did_call:
                time.sleep(PAUSE_SECONDS)
            print(f"[{i}/{len(cases)}] {case['name']}: running")
            ctx = pipeline.run(case["description"], case.get("context"),
                               progress=lambda m: print(f"     {m}"))
            did_call = True
            if ctx["status"] == "complete":
                path.write_text(json.dumps(ctx, indent=2, ensure_ascii=False), encoding="utf-8")
        rows.append(summarise(case, ctx))

    columns = ["name", "input", "context", "requirements", "grounding", "conflicts", "correction",
               "sdlc", "runner_up", "verdict", "expected", "matches_expectation", "status"]
    with (HERE / "results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns + ["run_id", "error"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    lines = ["# Evaluation results", "",
             "| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(c, "")).replace("|", "/") for c in columns) + " |")
    complete = [r for r in rows if r["status"] == "complete"]
    if complete:
        models = {r["sdlc"] for r in complete}
        matches = sum(r["matches_expectation"] == "yes" for r in complete)
        lines += ["", f"- Distinct SDLC models chosen: {len(models)} ({', '.join(sorted(models))})",
                  f"- Matched the expected model(s): {matches}/{len(complete)}",
                  "- 'Expected' is a hypothesis from the plan, not ground truth. Where a result differs, "
                  "read its justification and explain the difference in the viva."]
    (HERE / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
