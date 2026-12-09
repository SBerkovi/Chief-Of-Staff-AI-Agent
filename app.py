"""Streamlit interface. Run: streamlit run app.py"""
import json

import streamlit as st
from dotenv import load_dotenv

from agent import execute_approved, run_agent
from llm_client import model_label
from memory.store import PROFILE_PATH, load_profile, save_profile
from tracing.render import render

load_dotenv()
st.set_page_config(page_title="Chief-of-Staff Agent", page_icon="🗂️")
st.title("Personal Chief-of-Staff Agent")
st.caption("Daily briefing (T1) over synthetic data. Model: " + model_label())

with st.sidebar:
    st.header("Memory (synthetic profile)")
    profile = load_profile()
    prefs = profile.setdefault("preferences", {})
    start = st.text_input("No work before", value=prefs.get("work_day_start", "10:00"))
    end = st.text_input("No work after", value=prefs.get("work_day_end", "21:00"))
    if st.button("Save preferences"):
        prefs.update(work_day_start=start, work_day_end=end)
        save_profile(PROFILE_PATH, profile)
        st.success("Saved to data/profile.json")
    st.json(profile.get("goals", []), expanded=False)

prompt = st.text_area("Ask the agent", value="Review my meetings and tasks for tomorrow. Tell me the three most important "
                      "things I need to finish, identify schedule conflicts, and suggest how I should organize my day.")
if st.button("Run agent"):
    try:
        st.session_state.result = run_agent(prompt, load_profile())
    except Exception as exc:
        st.error(str(exc))

result = st.session_state.get("result")
if result:
    st.markdown(result["answer"])
    st.info("Stopped: " + result["stopped_reason"])
    for p in result["pending"]:
        if p["status"] != "pending":
            st.write(f"{p['id']} {p['tool']}: **{p['status']}**")
            continue
        st.warning(f"Pending {p['id']}: {p['tool']} {json.dumps(p['arguments'])}")
        c1, c2 = st.columns(2)
        if c1.button("Approve", key="a" + p["id"]):
            execute_approved(p, result["trace_file"], True)
            st.rerun()
        if c2.button("Decline", key="d" + p["id"]):
            execute_approved(p, result["trace_file"], False)
            st.rerun()
    with st.expander("Execution tree", expanded=True):
        st.code(render(result["trace_file"]), language=None)
    with st.expander("Tool trace (per step)"):
        st.json(result["trace"])
