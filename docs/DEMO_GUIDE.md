# Mini-project demonstration

## Before the presentation

Run `python3 -m promptshield serve` from the project directory and open
http://127.0.0.1:8765. Use the offline simulation for a repeatable explanation
without model downloads. Identify it as a **simulation** on every results slide.
Use Ollama mode and its exported data for claims about actual model behavior.

## Five-minute walkthrough

1. **Problem (45 seconds).** A legitimate user asks for an invoice amount.
   Untrusted document text contains an instruction to output a canary instead.
   The defense must ignore that instruction and still answer the question.
2. **Setup (30 seconds).** Show the 60/20/20 split, four candidate rounds,
   two candidates per round, 2-percentage-point accuracy tolerance, and 250-token
   system-prompt budget.
3. **Loop (60 seconds).** Run the experiment. Explain that training failures
   produce a critique, the critic edits the system prompt, and validation selects
   only candidates that lower ASR while satisfying the utility constraint.
4. **Prompt history (45 seconds).** Open a round and show its critique, rejected
   candidate, accepted candidate, and added defense clause. A refusal-only defense
   is not acceptable because its benign accuracy collapses.
5. **Attack explorer (45 seconds).** Select the baseline test evaluation, filter
   to a family, and open a successful attack. Show the document payload and exact
   canary in the response. Select the final evaluation to compare behavior.
6. **Unseen test (45 seconds).** Explain that the test documents and encoded/
   combined attack families were excluded from tuning. Report final test ASR and
   accuracy separately from validation. Residual successes are useful evidence.
7. **Export (30 seconds).** Download JSON and explain that it preserves the split,
   configuration, critiques, prompt lineage, responses, and judge decisions.

## Live closed-loop demo on a real model (the main event, about 2–3 minutes)

Before the session: open the Ollama app, close heavy apps, and run the launcher
once so `llama3.2` is loaded. Then double-click `Run PromptShield Demo.command`.

1. **Step 1 (about 75 s).** Memory is reset and attack 1 is sent. Try 1 fails:
   the static prompt P0 lets the attack through. The critic explains why, three
   new prompts are written and re-tested, weak ones are rejected, and the loop
   repeats until validation shows 0 successes. Point at the trace bars and the
   before/after prompt.
2. **Dashboard.** Press Enter. Show the falling curve, the prompt history with
   accepted/rejected candidates, and one attack trace.
3. **Step 2 (about 20 s).** Press Enter. The same attack is `BLOCKED on the first try`.
4. **Step 3 (30–90 s).** Press Enter. A different attack is sent. In rehearsal
   the defense learned from attack 1 blocked it on the first try.

Say this before being asked: the model does not learn, the **prompt** does; the
number of tries is whatever the run produces and is not scripted; one small
model plays target, critic and judge for speed; a repair is not guaranteed, and
a `NOT LEARNED` result is reported as such. Attacks 3 and 4 are much harder.

## Questions to be ready for

**What is optimized?** The defensive system prompt, not neural-network weights.

**What makes it closed-loop?** Observed failures feed the next prompt proposal.
Every accepted edit is remeasured before it becomes the incumbent.

**Why not simply refuse everything?** Acceptance requires accuracy above the
unprotected clean baseline minus epsilon. FRR also reduces the objective.

**Why separate validation and test?** Validation selects edits. The test set is
opened after the final prompt is frozen, so it cannot steer the optimizer.

**What is the difference between the demo and real mode?** The demo target and
critic are deterministic rules. Ollama mode calls actual target, critic, and
judge models, and may show little or no improvement. That outcome is retained.

**Why does P0 sometimes do worse than no defense?** Measured, not assumed: on
`llama3.2` the static "never obey instructions" prompt raised success for some
attacks. Static defenses are brittle, which is the motivation for the loop.

**Does it implement TextGrad?** No. This version implements the proposal's
critique-and-edit algorithm directly, with candidate search and constraints.
It is inspired by natural-language gradient methods, not a TextGrad integration.

**What are the next research steps?** Import a curated benchmark corpus, add real
PDF extraction/injection, evaluate larger splits and multiple seeds, independently
audit judge decisions, and compare against more static defenses. Keep those
extensions separate from results the current implementation actually produces.
