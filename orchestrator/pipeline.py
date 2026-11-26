"""Coordinator: a CrewAI Flow (AgentFlow) that hands work from agent to agent.

- runs the four agents in order, passing one growing shared-context dict;
  after the first analysis, Agent 1 revises the requirements once using
  Agent 2's conflicts, ambiguities and gaps, and Agent 2 re-analyses them
- saves the context and each stage's output to outputs/<run_id>/ (checkpoints)
- if a stage fails after its retries, stops and records which stage failed,
  so resume() can continue from that stage instead of starting over
- runs the correction loop: when the validator says an agent should redo its
  work, that agent and every later one run again, once, with the feedback
"""
import json
import logging
import os
import re
import time
import traceback
from datetime import datetime
from pathlib import Path

# CrewAI sends anonymous usage data unless told not to; keep runs on this machine.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
from crewai.flow.flow import Flow, listen, router, start  # noqa: E402

from agents.base_agent import AgentError
from agents.requirement_analyst import RequirementAnalyst
from agents.requirement_extractor import RequirementExtractor
from agents.sdlc_recommender import SDLCRecommender
from agents.validator import Validator
from config import MAX_CORRECTION_ROUNDS, OUTPUTS_DIR
from orchestrator.report import build_markdown

log = logging.getLogger("hospitalspec")

STAGES = ["extract", "analyse", "refine", "reanalyse", "recommend", "validate"]
STAGE_LABELS = {
    "extract": "Agent 1/4: extracting requirements",
    "analyse": "Agent 2/4: analysing requirements",
    "refine": "Agent 1/4: revising requirements to fix the conflicts, ambiguities and gaps",
    "reanalyse": "Agent 2/4: analysing the revised requirements",
    "recommend": "Agent 3/4: recommending an SDLC model",
    "validate": "Agent 4/4: validating the output",
}
TARGET_STAGE = {1: "extract", 2: "reanalyse", 3: "recommend"}


def make_run_id(description: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", description.lower()).strip("-")[:40].rstrip("-")
    return f"{datetime.now():%Y%m%d-%H%M%S}-{slug or 'run'}"


def revision_feedback(ctx: dict) -> dict:
    """Agent 2's findings, handed back to Agent 1 for the revision round."""
    details = ["Current requirement: " + f"{r['id']}: {r['text']}" for r in ctx["requirements"]]
    details += [f"Fix this {c['kind']} ({', '.join(c['requirement_ids'])}): {c['description']} "
                f"Suggested resolution: {c['resolution']}" for c in ctx["conflicts"]]
    details += [f"Cover this gap: {g['description']} Suggested: {g['suggested_requirement']}"
                for g in ctx["gaps"]]
    return {
        "title": "Findings from Agent 2 (revision round)",
        "message": "Agent 2 analysed your first requirement list. Write the complete, final list again: "
                   "keep the good requirements with their ids, rewrite each ambiguous one so it is "
                   "specific and testable, change the conflicting ones so the conflict is settled, and "
                   "add new requirements that cover every gap. Extra passages for the gaps are included above.",
        "details": details,
        "search_texts": [g["suggested_requirement"] for g in ctx["gaps"]],
    }


class AgentFlow(Flow):
    """CrewAI Flow that coordinates the four agents.

    Every step reads and extends the same shared context dict. Each step is a
    router that names the next step, so the flow can stop early (failure, out
    of scope) or loop back once when the validator asks for a correction.
    Route labels start with "to_" because CrewAI forbids a label that equals a
    step name.

    The steps are async on purpose: CrewAI runs sync steps on worker threads,
    and Streamlit can only update the page from the thread that called
    kickoff(). Async steps run on that thread (the agents still block, which
    is fine because the steps run one after another).
    """

    def __init__(self, pipeline: "Pipeline", ctx: dict, start_stage: str, notify, **kwargs):
        super().__init__(**kwargs)
        self.pipeline, self.ctx, self.start_stage, self.notify = pipeline, ctx, start_stage, notify

    def _go(self, stage: str, next_label: str) -> str:
        return next_label if self.pipeline._step(self.ctx, stage, self.notify) else "stopped"

    @start()
    async def begin(self):
        pass

    @router(begin)
    async def route_start(self):
        return "to_" + self.start_stage  # resume() starts mid-way

    @router("to_extract")
    async def extract(self):
        return self._go("extract", "to_analyse")

    @router("to_analyse")
    async def analyse(self):
        return self._go("analyse", "to_refine")

    @router("to_refine")
    async def refine(self):
        return self._go("refine", "to_reanalyse")

    @router("to_reanalyse")
    async def reanalyse(self):
        return self._go("reanalyse", "to_recommend")

    @router("to_recommend")
    async def recommend(self):
        return self._go("recommend", "to_validate")

    @router("to_validate")
    async def validate(self):
        if not self.pipeline._step(self.ctx, "validate", self.notify):
            return "stopped"
        stage = self.pipeline._correction_stage(self.ctx, self.notify)
        return "to_" + stage if stage else "approved"

    @listen("approved")
    async def complete(self):
        self.pipeline._finish(self.ctx, self.notify)


class Pipeline:
    def __init__(self, extractor=None, analyst=None, recommender=None, validator=None,
                 outputs_dir: Path = OUTPUTS_DIR):
        self.extractor = extractor or RequirementExtractor()
        self.analyst = analyst or RequirementAnalyst()
        self.recommender = recommender or SDLCRecommender()
        self.validator = validator or Validator()
        self.outputs_dir = Path(outputs_dir)

    # ------------------------------------------------------------ public API
    def run(self, description: str, user_context: dict | None = None,
            progress=None, run_id: str | None = None) -> dict:
        description = description.strip()
        ctx = {
            "run_id": run_id or make_run_id(description),
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "description": description,
            "user_context": {k: v for k, v in (user_context or {}).items() if v},
            "status": "running",
            "failed_stage": None,
            "error": None,
            "feedback": {},
            "correction": {"ran": False},
            "stage_times": {},
        }
        return self._execute(ctx, STAGES[0], progress)

    def resume(self, run_id: str, progress=None) -> dict:
        """Continue a failed run from the stage that failed."""
        ctx = self.load(run_id)
        if ctx.get("status") != "failed":
            return ctx
        return self._execute(ctx, ctx["failed_stage"], progress)

    def load(self, run_id: str) -> dict:
        return json.loads((self.outputs_dir / run_id / "context.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------ main loop
    def _execute(self, ctx: dict, start_stage: str, progress) -> dict:
        ctx.update(status="running", failed_stage=None, error=None)
        AgentFlow(self, ctx, start_stage, progress or (lambda message: None),
                  suppress_flow_events=True).kickoff()
        return ctx  # complete, failed or out of scope; already saved

    def _step(self, ctx: dict, stage: str, notify) -> bool:
        """Run one agent stage and checkpoint it. False if the run must stop."""
        prefix = "Correction round: " if ctx["correction"]["ran"] else ""
        notify(f"{prefix}{STAGE_LABELS[stage]}…")
        started = time.time()
        try:
            output = self._run_stage(stage, ctx)
        except AgentError as exc:
            return self._fail(ctx, stage, exc.message)
        except Exception as exc:  # unexpected bug: keep the traceback in the log
            log.error("Stage %s crashed:\n%s", stage, traceback.format_exc())
            return self._fail(ctx, stage, f"unexpected error: {exc!r}")
        ctx["stage_times"][stage] = round(time.time() - started, 1)
        self._save_stage(ctx, stage, output)
        self._save(ctx)
        if stage == "extract" and not ctx["scope"].get("in_scope", False):
            ctx["status"] = "out_of_scope"
            self._save(ctx)
            return False
        return True

    def _correction_stage(self, ctx: dict, notify) -> str | None:
        """The stage the validator sends work back to, or None. Only one round is allowed."""
        validation = ctx["validation"]
        if not (validation["needs_correction"] and not ctx["correction"]["ran"] and MAX_CORRECTION_ROUNDS > 0):
            return None
        target = validation["correction_target"]
        stage = TARGET_STAGE[target]
        ctx["correction"] = {
            "ran": True,
            "target_agent": target,
            "reason": validation["correction_reason"],
            "feedback": validation["correction_feedback"],
            "before": self._snapshot(ctx),
        }
        ctx["feedback"] = {stage: validation["correction_feedback"]}
        notify(f"Correction round: the validator sent work back to Agent {target} "
               f"({validation['correction_reason']})")
        return stage

    def _finish(self, ctx: dict, notify) -> None:
        if ctx["correction"]["ran"] and "after" not in ctx["correction"]:
            ctx["correction"]["after"] = self._snapshot(ctx)
        ctx["feedback"] = {}
        ctx["status"] = "complete"
        ctx["completed_at"] = datetime.now().isoformat(timespec="seconds")
        ctx["llm_calls"] = sum(a.calls for a in (self.extractor, self.analyst, self.recommender, self.validator))
        self._save(ctx)
        (self._run_dir(ctx) / "report.md").write_text(build_markdown(ctx), encoding="utf-8")
        notify("Done")

    def _run_stage(self, stage: str, ctx: dict) -> dict:
        feedback = ctx["feedback"].get(stage)
        if stage == "extract":
            previous = None
            if feedback and ctx.get("scope"):
                previous = {"scope": ctx["scope"], "retrieved_chunks": ctx["retrieved_chunks"]}
            out = self.extractor.run(ctx["description"], ctx["user_context"], feedback, previous)
            ctx.update(scope=out["scope"], retrieved_chunks=out["retrieved_chunks"],
                       requirements=out["requirements"])
        elif stage in ("analyse", "reanalyse"):
            out = self.analyst.run(ctx["scope"], ctx["requirements"], feedback)
            ctx.update(requirements=out["requirements"], conflicts=out["conflicts"], gaps=out["gaps"])
        elif stage == "refine":
            ctx["first_analysis"] = {"requirements": ctx["requirements"],
                                     "conflicts": ctx["conflicts"], "gaps": ctx["gaps"]}
            previous = {"scope": ctx["scope"], "retrieved_chunks": ctx["retrieved_chunks"]}
            out = self.extractor.run(ctx["description"], ctx["user_context"],
                                     revision_feedback(ctx), previous)
            ctx.update(retrieved_chunks=out["retrieved_chunks"], requirements=out["requirements"])
        elif stage == "recommend":
            out = self.recommender.run(ctx["scope"], ctx["requirements"], ctx["conflicts"],
                                       ctx["gaps"], feedback)
            ctx["sdlc"] = out
        elif stage == "validate":
            out = self.validator.run(ctx)
            ctx["validation"] = out["validation"]
            for r in ctx["requirements"]:
                s = out["support"].get(r["id"], {})
                r["support_status"] = s.get("status", "unsupported")
                r["support_score"] = s.get("best_score", 0.0)
        else:
            raise ValueError(stage)
        return out

    # ------------------------------------------------------------ helpers
    def _fail(self, ctx: dict, stage: str, message: str) -> bool:
        ctx.update(status="failed", failed_stage=stage, error=message)
        self._save(ctx)
        return False

    @staticmethod
    def _snapshot(ctx: dict) -> dict:
        v = ctx.get("validation", {})
        return {
            "grounding_rate": v.get("grounding_rate"),
            "verdict": v.get("verdict"),
            "num_requirements": len(ctx.get("requirements", [])),
            "recommended": ctx.get("sdlc", {}).get("recommended"),
        }

    def _run_dir(self, ctx: dict) -> Path:
        path = self.outputs_dir / ctx["run_id"]
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _save(self, ctx: dict) -> None:
        (self._run_dir(ctx) / "context.json").write_text(
            json.dumps(ctx, indent=2, ensure_ascii=False), encoding="utf-8")

    def _save_stage(self, ctx: dict, stage: str, output: dict) -> None:
        suffix = "_correction" if ctx["correction"]["ran"] else ""
        number = STAGES.index(stage) + 1
        (self._run_dir(ctx) / f"stage{number}_{stage}{suffix}.json").write_text(
            json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
