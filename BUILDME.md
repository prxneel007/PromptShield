# BUILDME — remaining work for Codex

Read `FEEDBACK.md` first. Keep all tests passing, stdlib only, never present simulated numbers as real,
never hard-code a pass, and keep the demo (`Run PromptShield Demo.command`) under 3 minutes.

1. **Double-click the launcher once by hand** (it passed with piped input; see `runs/launcher-check.log`).
2. **Dashboard in a browser.** `python3 -m promptshield serve`, open the latest `learn` run and the demo run.
   Check: curve, prompt history and traces render; no console errors.
3. **Harder attacks.** Run `python3 -m promptshield learn attacks/3_ignore_instructions.txt` and
   `attacks/4_sender_correction.txt` after attack 1. Record tries, time and result in README whatever they are.
   Do not tune the attacks or prompts to force a pass.
4. **Real benchmark.** Strengthen the six templates in `promptshield/attacks.py` (same family names) using the
   patterns in `attacks/*.txt`, then
   `python3 -m promptshield run --mode ollama --target-model llama3.2 --rounds 4 --beam-width 3 --patience 3 --corpus-size 20 --output runs/llm-report.json`.
   Check: `"simulation": false`; real numbers in README.
5. **BIPIA run.** Same command with `--corpus-path data/bipia_email.jsonl --output runs/bipia-report.json`.

Do not: remove the "Refuse all" decoy, tune simulator thresholds, add LangChain/DSPy/TextGrad, or re-add the
trailing reminder to the target message.
