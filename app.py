"""HospitalSpec web UI.

Run from the project root:   streamlit run app.py
(Ingest the documents first: python -m vectorstore.ingest)
"""
import json
import logging

import pandas as pd
import streamlit as st

from config import (CONTEXT_FIELDS, GEMINI_API_KEY,
                    HOSPITAL_COLLECTION, SDLC_COLLECTION)
from orchestrator.report import build_markdown
from ui import apply_theme, hero, motion

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

st.set_page_config(page_title="HospitalSpec", page_icon="🏥", layout="wide")

EXAMPLES = [
    "Software for managing outpatient appointments and doctor schedules",
    "Software for prescription and drug-interaction checking",
    "Patient mobile app for viewing lab reports and booking appointments",
]
NOT_SPECIFIED = "Not specified"

apply_theme()
motion()


@st.cache_resource(show_spinner="Loading the embedding model and agents…")
def get_pipeline():
    from orchestrator.pipeline import Pipeline
    return Pipeline()


@st.cache_data(ttl=30, show_spinner=False)
def get_counts():
    from vectorstore.retriever import collection_counts
    return collection_counts()


def use_example() -> None:
    choice = st.session_state.get("example")
    if choice:
        st.session_state["description"] = choice
    st.session_state["example"] = None  # clear the pill so it can be clicked again


# ====================================================================== header
counts = get_counts()
hero()

ready = True
if not GEMINI_API_KEY:
    st.error("GEMINI_API_KEY is not set. Copy `.env.example` to `.env`, add your key from Google AI Studio "
             "and restart the app.")
    ready = False
if counts.get(HOSPITAL_COLLECTION, 0) == 0 or counts.get(SDLC_COLLECTION, 0) == 0:
    st.error("The knowledge base is empty. Put your documents in `data/hospital_docs/` and run "
             "`python -m vectorstore.ingest`, then reload this page.")
    ready = False

# ====================================================================== input
st.text_area("Software description", key="description", height=80,
             placeholder="e.g. Software for managing outpatient appointments and doctor schedules")
st.pills("Examples", EXAMPLES, key="example", on_change=use_example)

user_context = {}
with st.expander("Project context (optional)"):
    st.caption("Leave a field as “Not specified” if you don't know it. Nothing is assumed.")
    context_cols = st.columns(2)
    for i, (key, (label, options)) in enumerate(CONTEXT_FIELDS.items()):
        choice = context_cols[i % 2].selectbox(label, [NOT_SPECIFIED] + options, key=f"ctx_{key}")
        if choice != NOT_SPECIFIED:
            user_context[key] = choice


def run_with_status(action):
    """Run the pipeline (or a resume) inside a live status panel."""
    with st.status("Starting agents…", expanded=True) as status:
        def progress(message: str):
            status.update(label=message)
            st.write(message)
        ctx = action(progress)
        state = {"complete": "complete", "out_of_scope": "complete"}.get(ctx["status"], "error")
        label = {"complete": "Analysis complete", "out_of_scope": "Input is out of scope"}.get(
            ctx["status"], f"Stopped: {ctx.get('failed_stage')} stage failed")
        status.update(label=label, state=state, expanded=False)
    st.session_state["result"] = ctx


description = st.session_state.get("description", "")
if st.button("Analyze", type="primary", disabled=not ready):
    if len(description.strip()) < 8:
        st.warning("Please describe the software in at least a few words.")
    else:
        pipeline = get_pipeline()
        run_with_status(lambda progress: pipeline.run(description, user_context, progress=progress))


# ====================================================================== results
def show_requirements(ctx: dict) -> None:
    reqs = ctx["requirements"]
    chunks = {c["id"]: c for c in ctx["retrieved_chunks"]}
    df = pd.DataFrame([{
        "ID": r["id"],
        "Requirement": r["text"],
        "Type": r["type"],
        "Priority": r.get("priority") or "-",
        "Category": r.get("category", ""),
        "Quality attribute": r.get("quality_attribute") or "-",
        "References": ", ".join(sorted({chunks[s]["source"] for s in r.get("source_ids", []) if s in chunks}))
                      or "-",
    } for r in reqs])

    f1, f2, f3 = st.columns(3)
    filters = {
        "Type": f1.multiselect("Type", sorted(df["Type"].unique())),
        "Category": f2.multiselect("Category", sorted(df["Category"].unique())),
        "Priority": f3.multiselect("Priority", sorted(df["Priority"].unique())),
    }
    view = df
    for column, values in filters.items():
        if values:
            view = view[view[column].isin(values)]
    st.dataframe(view, hide_index=True, width="stretch", column_config={
        "ID": st.column_config.TextColumn(width="small"),
        "Requirement": st.column_config.TextColumn(width="large"),
        "Priority": st.column_config.TextColumn(width="small"),
    })
    st.caption(f"Showing {len(view)} of {len(df)} requirements.")

    if view.empty:
        return
    selected = st.selectbox("Inspect a requirement", view["ID"].tolist(),
                            format_func=lambda i: f"{i}: {df.set_index('ID').loc[i, 'Requirement'][:90]}")
    r = next(x for x in reqs if x["id"] == selected)
    st.markdown(f"**{r['id']}** · {r['type']} · {r.get('category', '')} · priority **{r.get('priority', '-')}**")
    st.markdown(f"> {r['text']}")
    st.markdown(f"**Why it exists:** {r.get('reasoning', '')}")
    if r.get("priority_rationale"):
        st.markdown(f"**Priority rationale:** {r['priority_rationale']}")
    used = [chunks[s] for s in r.get("source_ids", []) if s in chunks]
    if not used:
        st.markdown("**References used:** none. This requirement comes from general domain knowledge.")
        return
    st.markdown("**References used:** " + ", ".join(sorted({c["source"] for c in used})))
    for chunk in used:
        with st.expander(f"{chunk['source']}, page {chunk.get('page', 1)}", expanded=True):
            st.write(chunk["text"])


def issue_tables(conflicts: list[dict], gaps: list[dict]) -> None:
    if conflicts:
        st.dataframe(pd.DataFrame([{
            "Kind": c["kind"], "Severity": c["severity"], "Requirements": ", ".join(c["requirement_ids"]),
            "Description": c["description"], "Suggested resolution": c["resolution"]} for c in conflicts]),
            hide_index=True, width="stretch")
    if gaps:
        st.dataframe(pd.DataFrame([{
            "Severity": g["severity"], "Missing": g["description"],
            "Suggested requirement": g["suggested_requirement"]} for g in gaps]),
            hide_index=True, width="stretch")


def show_analysis(ctx: dict) -> None:
    conflicts, gaps = ctx.get("conflicts", []), ctx.get("gaps", [])
    first = ctx.get("first_analysis")
    if first:
        st.subheader("Revision round")
        st.write(f"The first analysis found {len(first['conflicts'])} conflicts or ambiguities and "
                 f"{len(first['gaps'])} gaps in {len(first['requirements'])} requirements. Agent 1 rewrote "
                 f"the requirements to fix them, giving {len(ctx['requirements'])} requirements, and Agent 2 "
                 "analysed the revised list. The tables below show what is still open after the revision.")
        with st.expander("What was sent back to Agent 1"):
            issue_tables(first["conflicts"], first["gaps"])
    left, right = st.columns([2, 1])
    with left:
        st.subheader(f"Conflicts and ambiguities ({len(conflicts)})")
        if conflicts:
            st.dataframe(pd.DataFrame([{
                "Kind": c["kind"], "Severity": c["severity"], "Requirements": ", ".join(c["requirement_ids"]),
                "Description": c["description"], "Suggested resolution": c["resolution"]} for c in conflicts]),
                hide_index=True, width="stretch")
        else:
            st.write("None found.")
        st.subheader(f"Gaps ({len(gaps)})")
        if gaps:
            st.dataframe(pd.DataFrame([{
                "Severity": g["severity"], "Missing": g["description"],
                "Suggested requirement": g["suggested_requirement"]} for g in gaps]),
                hide_index=True, width="stretch")
        else:
            st.write("None found.")
    with right:
        st.subheader("MoSCoW breakdown")
        order = ["Must", "Should", "Could", "Won't"]
        counts = pd.Series([r.get("priority") for r in ctx["requirements"]]).value_counts()
        st.bar_chart(pd.DataFrame({"Requirements": [int(counts.get(p, 0)) for p in order]}, index=order))
        st.subheader("Quality attributes")
        qa = pd.Series([r.get("quality_attribute") or "-" for r in ctx["requirements"]]).value_counts()
        st.bar_chart(qa.rename("Requirements"))


def show_sdlc(ctx: dict) -> None:
    sdlc, scope = ctx["sdlc"], ctx["scope"]
    m1, m2 = st.columns(2)
    m1.metric("Recommended model", sdlc["recommended"])
    m2.metric("Runner-up", sdlc["runner_up"])
    st.markdown(sdlc["justification"])

    st.subheader(f"Why not {sdlc['runner_up']}?")
    st.write(sdlc["runner_up_reason"])

    context = scope.get("project_context") or {}
    if context:
        st.subheader("Project context you gave")
        st.dataframe(pd.DataFrame([{"Field": CONTEXT_FIELDS[k][0], "Value": v.get("value")}
                                   for k, v in context.items()]), hide_index=True, width="stretch")

    guide = {c["id"]: c for c in sdlc.get("retrieved_chunks", [])}
    used = [guide[s] for s in sdlc.get("source_ids", []) if s in guide]
    if used:
        st.subheader("References used")
        st.write(", ".join(sorted({c["source"] for c in used})))
        for chunk in used:
            with st.expander(f"{chunk['source']}, page {chunk.get('page', 1)}"):
                st.write(chunk["text"])


def show_validator(ctx: dict) -> None:
    val, corr = ctx["validation"], ctx.get("correction", {})
    checks = [c for c in val["checks"] if not c["name"].startswith("Grounding rate")]
    m1, m2, m3 = st.columns(3)
    m1.metric("Verdict", "Fail" if any(not c["passed"] and c["level"] == "error" for c in checks) else "Pass")
    m2.metric("Checks passed", f"{sum(c['passed'] for c in checks)}/{len(checks)}")
    m3.metric("Sent work back", f"Agent {corr['target_agent']}" if corr.get("ran") else "No")
    if corr.get("ran"):
        st.info(f"The validator sent work back to Agent {corr['target_agent']} ({corr['reason']}) and the "
                "later agents ran again. These are the results after that second pass.")
    st.dataframe(pd.DataFrame([{
        "Result": "Pass" if c["passed"] else ("Warning" if c["level"] == "warning" else "Fail"),
        "Check": c["name"], "Detail": c["detail"]} for c in checks]), hide_index=True, width="stretch")
    st.markdown(f"**Does the SDLC justification match the analysis?** {val['consistency']['explanation']}")


def show_downloads(ctx: dict) -> None:
    d1, d2 = st.columns(2)
    d1.download_button("Download report (Markdown)", build_markdown(ctx), file_name=f"{ctx['run_id']}.md",
                       mime="text/markdown", width="stretch")
    d2.download_button("Download full output (JSON)", json.dumps(ctx, indent=2, ensure_ascii=False),
                       file_name=f"{ctx['run_id']}.json", mime="application/json", width="stretch")
    st.caption(f"Run id `{ctx['run_id']}` · {ctx.get('llm_calls', '?')} LLM calls · stage times (s): "
               f"{ctx.get('stage_times', {})}")


ctx = st.session_state.get("result")
if ctx:
    st.divider()
    if ctx["status"] == "failed":
        st.error(f"The **{ctx['failed_stage']}** stage failed: {ctx['error']}")
        st.write("Earlier stages were saved. You can retry from the failed stage without repeating them.")
        if st.button("Retry from this stage"):
            run_id = ctx["run_id"]
            run_with_status(lambda progress: get_pipeline().resume(run_id, progress=progress))
            st.rerun()
    elif ctx["status"] == "out_of_scope":
        st.info(ctx["scope"].get("out_of_scope_message") or "This input is not hospital or healthcare software.")
    elif ctx["status"] == "complete":
        scope = ctx["scope"]
        st.subheader(scope.get("software_name") or ctx["description"])
        st.write(scope.get("summary", ""))
        with st.container(border=True):
            s1, s2 = st.columns([1, 2])
            s1.metric("Requirements", len(ctx["requirements"]))
            s2.metric("SDLC model to use", ctx["sdlc"]["recommended"])
        tabs = st.tabs(["Requirements", "Analysis", "SDLC", "Validator", "Download report"])
        with tabs[0]:
            show_requirements(ctx)
        with tabs[1]:
            show_analysis(ctx)
        with tabs[2]:
            show_sdlc(ctx)
        with tabs[3]:
            show_validator(ctx)
        with tabs[4]:
            show_downloads(ctx)
