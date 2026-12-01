# Speaker notes: final presentation

**Slide 1.** Introduce the team and the one-line idea: we do not retrain the model, we automatically rewrite and test its system prompt until injected attacks stop working. Check Aaron's roll number before presenting.

**Slide 2.** Walk through the example. Stress that every attack in the project uses a harmless canary string, so we can measure success exactly and nothing harmful is ever generated.

**Slide 3.** This is the research gap from Review 1: prompt defenses are cheap but static, training defenses are strong but expensive. We make the prompt defense adaptive while protecting normal accuracy.

**Slide 4.** Related work on attacks: Greshake defined indirect injection; our attack families come from Perez & Ribeiro, HouYi and Liu et al. We use 40 real emails from BIPIA.

**Slide 5.** Existing defenses: Spotlighting is our static starting prompt P₀. The training defenses (Instruction Hierarchy, StruQ, SecAlign) need model weights, and CaMeL needs a redesign of the app.

**Slide 6.** Prompt optimization: our loop follows ProTeGi (critique as a textual gradient) and OPRO (score history). We planned TextGrad and DSPy but wrote the loop ourselves so every step is visible. RPO is the closest prior work but targets jailbreaks, not documents.

**Slide 7.** The gap: no prior work adapts a prompt-level defense against document injection while holding benign accuracy. That is exactly what the next slides build.

**Slide 8.** Architecture in one picture: three front ends (CLI, dashboard with live chat, Streamlit) all call the same engine in optimizer.py. Models sit behind providers.py, so the target, critic and judge can be swapped (Ollama, Gemini critic, or the offline simulator). Everything is stored in SQLite with prompt lineage.

**Slide 9.** This is the heart of the project. Failures feed the critic, the critic’s diagnosis feeds the editor, and every candidate is measured again before it can replace the current prompt. That feedback is what makes it closed-loop.

**Slide 10.** Point out the one change from Review 1: we filter to candidates that pass the constraints first, then take the best score, so a round is never wasted on an infeasible winner. In the offline demo a “refuse all” prompt gets 0% attacks but 0% accuracy, and the rule rejects it.

**Slide 11.** Keep this quick. If asked about TextGrad or DSPy: we wrote the critique-and-edit loop ourselves so every step is visible and the project runs with no dependencies.

**Slide 12.** Quick tour of the repository so examiners know where each idea lives. Mention the 32 tests and that everything is standard-library Python.

**Slide 13.** Novelty. Lead with the first two cards: prompt optimizers like ProTeGi and OPRO tune for accuracy; we point that loop at attacks, and the acceptance rule makes security and utility hold together. Then memory without regressions, judge-free canary scoring, leak-proof splits, and no model weights needed.

**Slide 14.** Switch to the terminal and run the launcher. While step 1 runs, read the critic’s explanation aloud. After it finishes, point at the trace bars and the before/after prompt, then press Enter for the dashboard. If anything fails live, say so: a NOT LEARNED result is a real outcome, and the recorded results are on the next slide.

**Slide 15.** These are measured on a real model, not simulated. Step 1 took 72 seconds, the re-send 18 seconds, the new attack 28 seconds. Attack 2 was never trained on, yet the prompt learned from attack 1 blocked it: some generalization, on a small sample.

**Slide 16.** Say clearly this table is the offline simulator, used to test the whole pipeline (splits, held-out families, constraints, lineage) reproducibly in seconds. The previous slide is the real-model evidence.

**Slide 17.** Say these before being asked. The number of tries is not scripted. Llama 3.2 is a 3B model, smaller than planned.

**Slide 18.** Close with the one sentence: we turned a static prompt defense into one that learns from failed attacks, without touching the model and without losing accuracy.

**Slide 19.** Invite the examiner to write an attack. Backup answers are in docs/DEMO_GUIDE.md and docs/PromptShield_Explained.pdf.
