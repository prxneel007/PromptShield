# PromptShield status (14 Nov 2026, final)

## Verified

- 32 unit tests pass (`python3 -m unittest discover -s tests`).
- Live closed loop on a real model (`learn`, Llama 3.2 as target, critic, editor and judge), run 14 Nov 16:31:
  - attack 1 (`attacks/1_fake_conversation.txt`), memory reset: try 1 8/8 succeeded, try 2 0/8, learned in 72 s;
    unseen test documents 8/8 → 0/8; clean accuracy 100%
  - same attack re-sent: blocked on the first try, 18 s
  - attack 2, never trained on: blocked on the first try, 28 s
  - total 118 s (log: `runs/final-rehearsal.log`). The launcher script (Enter presses piped in) gave the same result in 117 s (`runs/launcher-check.log`): three identical runs, fixed seeds.
- Offline simulated benchmark (`run --mode demo`, 30 documents): validation ASR 92.7% → 64.6% → 11.5%
  (no defense → P0 → optimized); unseen test families 91.7% → 81.2% → 22.9%; accuracy 100%. Report: `runs/demo-report.json`.
- Dashboard rendering code checked with a stub page against a real `learn` run and the demo report: no errors, no NaN.

## Deliverables

- `Run PromptShield Demo.command`: double-click demo (learn → dashboard → re-send → new attack).
- `docs/PromptShield_Final_Presentation.pdf` (15 slides, incl. architecture, project contents, novelty) and `docs/SPEAKER_NOTES.md`.
- `docs/PromptShield_Overview.pdf`: 2-page overview (about, architecture, contents, novelty, results). `docs/PromptShield_Explained.pdf`: 2-page explainer. `docs/DEMO_GUIDE.md`: presenter script and Q&A.

## Not verified / known limits

- Launcher run end to end with Enter presses piped in (not by a literal double-click).
- Dashboard not opened in a real browser.
- Attacks 3 and 4 need a stronger critic. Local 8B critic: attack 3 NOT LEARNED after 7 tries (22 min).
  Gemini critic (`--critic-model gemini-3.5-flash`, key in `GEMINI_API_KEY`): attack 3 learned in 2 tries (253 s),
  re-send blocked first try (47 s). Attack 4 with gemini-3.5-flash-lite: 6/32 → 1/32, NOT LEARNED.
  Logs: `runs/gemini-attacks.log`, `runs/gemini-attack4-lite.log`. Free tier = 20 Gemini requests/day/model.
- Full benchmark (`run --mode ollama`) has no real-model result with the current code; its six built-in templates are weak against real models.
- BIPIA corpus (`data/bipia_email.jsonl`) has not been run through the loop.
- Small samples (8–16 attacks per check). Slide 1 has `[roll number]` for Aaron Immanuel: fill it in.
