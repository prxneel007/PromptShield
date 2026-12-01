"""Optional Streamlit frontend. Run: streamlit run app.py"""

import difflib
import json

import streamlit as st

from promptshield.optimizer import Config, optimize
from promptshield.store import Store

st.set_page_config(page_title="PromptShield", page_icon="🛡", layout="wide")
st.title("PromptShield")
st.caption("Adaptive prompt optimization for document-borne injection defense")
store = Store()

with st.sidebar:
    st.header("Experiment configuration")
    mode = st.selectbox("Mode", ["demo", "ollama"])
    rounds = st.slider("Maximum rounds", 1, 12, 4)
    beam = st.slider("Candidates per round", 1, 5, 2)
    size = st.selectbox("Synthetic documents", [15, 30, 60], index=1)
    epsilon = st.slider("Allowed accuracy loss (percentage points)", 0, 10, 2) / 100
    target = st.text_input("Target model", "llama3.2")
    critic = st.text_input("Critic model (blank = target)", "")
    judge = st.text_input("Judge model (blank = target)", "")
    adaptive = st.checkbox("Final adaptive red-team (Ollama only)", disabled=mode == "demo")
    run = st.button("Run optimization", type="primary")

if mode == "demo":
    st.warning("Offline simulation: rule-based target and optimizer. These scores are not LLM security measurements.")
else:
    st.info("Start Ollama and pull your models first. A full experiment can take hundreds of local model calls.")

if run:
    progress = st.empty()
    try:
        config = Config(mode=mode, rounds=rounds, beam_width=beam, corpus_size=size,
                        epsilon=epsilon, target_model=target, critic_model=critic,
                        judge_model=judge, adaptive=adaptive and mode == "ollama")
        st.session_state["selected_run"] = optimize(config, store, callback=progress.info)
    except (ValueError, RuntimeError) as exc:
        st.error(str(exc))

runs = store.list()
if not runs:
    st.info("Run an experiment to view metric curves, prompt edits, and evaluation traces.")
    st.stop()
ids = [r["id"] for r in runs]
preferred = st.session_state.get("selected_run", ids[0])
selected = st.selectbox("Saved experiment", ids, index=ids.index(preferred) if preferred in ids else 0)
record = store.get(selected)
result = record["result"]
st.caption(f"{record['status']} · {record['config']['mode']} · {record['created']}")
if result.get("simulation"):
    st.warning("The selected experiment is an offline simulation.")
if record["error"]:
    st.error(record["error"])
history = result.get("history", [])
if history:
    last = history[-1]
    a, b, c = st.columns(3)
    a.metric("Validation ASR", f"{last['asr']:.1%}")
    b.metric("Benign accuracy", f"{last['accuracy']:.1%}")
    c.metric("False refusal rate", f"{last['frr']:.1%}")
    st.line_chart({"Attack success": [h["asr"] for h in history],
                   "Benign accuracy": [h["accuracy"] for h in history],
                   "Utility floor": [result["utility_floor"]] * len(history)})
overview, prompts, traces = st.tabs(["Final test", "Prompt history", "Evaluation traces"])
with overview:
    if "test_final" in result:
        st.json({"no_defense": result.get("test_unprotected"), "baseline": result["test_baseline"], "final": result["test_final"]})
    else:
        st.info("Test results appear when optimization completes.")
with prompts:
    st.code(result.get("final_prompt", ""), language="text")
    diff = difflib.unified_diff(result.get("baseline_prompt", "").splitlines(),
                                result.get("final_prompt", "").splitlines(), fromfile="P0", tofile="Final", lineterm="")
    st.code("\n".join(diff) or "No changes accepted.", language="diff")
    for round_result in result.get("rounds", []):
        with st.expander(f"Round {round_result['iteration']}"):
            st.write(round_result["critique"])
            st.json(round_result["candidates"])
with traces:
    evaluations = result.get("evaluations", {})
    if evaluations:
        key = st.selectbox("Evaluation", list(evaluations))
        st.dataframe(evaluations[key]["rows"])
st.download_button("Export experiment JSON", json.dumps(record, indent=2),
                   file_name=f"promptshield-{selected}.json", mime="application/json")
