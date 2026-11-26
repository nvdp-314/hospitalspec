"""Command-line version of HospitalSpec, using the same pipeline as the website.

Examples (from the project root):
    python main.py "Software for managing outpatient appointments and doctor schedules"
    python main.py "Patient mobile app for reports" --stability "Evolving, likely to change often" --feedback "Weekly or more often"
    python main.py --resume 20261125-101500-software-for-managing-outpatient
"""
import argparse
import logging
import sys

from config import CONTEXT_FIELDS, OUTPUTS_DIR
from orchestrator.pipeline import Pipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="Requirements and SDLC recommendation for hospital software.")
    parser.add_argument("description", nargs="?", help="one-line description of the software")
    parser.add_argument("--team-size", choices=CONTEXT_FIELDS["team_size"][1])
    parser.add_argument("--timeline", choices=CONTEXT_FIELDS["timeline"][1])
    parser.add_argument("--stability", choices=CONTEXT_FIELDS["requirement_stability"][1])
    parser.add_argument("--feedback", choices=CONTEXT_FIELDS["client_feedback"][1])
    parser.add_argument("--resume", metavar="RUN_ID", help="continue a failed run from its failed stage")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(message)s")
    pipeline = Pipeline()
    progress = lambda message: print(f"  {message}")

    if args.resume:
        ctx = pipeline.resume(args.resume, progress=progress)
    elif args.description:
        context = {"team_size": args.team_size, "timeline": args.timeline,
                   "requirement_stability": args.stability, "client_feedback": args.feedback}
        ctx = pipeline.run(args.description, context, progress=progress)
    else:
        parser.error("give a description or --resume RUN_ID")

    print()
    if ctx["status"] == "failed":
        print(f"FAILED at stage '{ctx['failed_stage']}': {ctx['error']}")
        print(f"Retry with: python main.py --resume {ctx['run_id']}")
        return 1
    if ctx["status"] == "out_of_scope":
        print(ctx["scope"].get("out_of_scope_message"))
        return 0

    sdlc, val = ctx["sdlc"], ctx["validation"]
    print(f"Software:         {ctx['scope'].get('software_name')}")
    print(f"Requirements:     {len(ctx['requirements'])}")
    print(f"Conflicts:        {len(ctx['conflicts'])}   Gaps: {len(ctx['gaps'])}")
    print(f"Recommended SDLC: {sdlc['recommended']}, runner-up {sdlc['runner_up']}")
    print(f"Grounding rate:   {val['grounding_rate']:.0%}")
    print(f"Verdict:          {val['verdict']}   Correction round: {'yes' if ctx['correction']['ran'] else 'no'}")
    print(f"Report:           {OUTPUTS_DIR / ctx['run_id'] / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
