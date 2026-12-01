import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .attacks import HELD_OUT_FAMILIES, custom_templates
from .optimizer import Config, optimize
from .providers import BASELINE_PROMPT
from .store import Store


def learn(args, store):
    """Attack → fail → critique/edit until blocked → remember. Re-running the same attack starts from the learned prompt."""
    memory_path = Path(args["memory"])
    memory = {"prompt": BASELINE_PROMPT, "attacks": {}}
    if memory_path.exists() and not args["reset"]:
        memory = json.loads(memory_path.read_text(encoding="utf-8"))
    name, text = Path(args["attack"]).stem, Path(args["attack"]).read_text(encoding="utf-8").strip()
    # Earlier learned attacks are re-tested too, so a new fix cannot silently undo an old one.
    attacks = {**memory["attacks"], name: text}
    templates = custom_templates(attacks)
    config = Config(mode="ollama", rounds=args["tries"], patience=args["tries"], beam_width=args["beam_width"],
                    corpus_size=args["corpus_size"], target_model=args["target_model"],
                    critic_model=args["critic_model"], judge_model=args["judge_model"], base_url=args["base_url"])
    print(f"Attack: {name}   Target: {config.target_model}   Critic: {config.critic_model or config.target_model}")
    print(f"Defense memory: {len(memory['attacks'])} attack(s) learned so far\n")
    seen = set()
    def progress(phase):
        phase = phase.split(" · ")[0]
        if phase not in seen or phase.startswith("Round"):
            seen.add(phase)
            print("  ..", phase, flush=True)
    result = store.get(optimize(config, store, callback=progress, attacks=templates, start_prompt=memory["prompt"]))["result"]
    count = lambda m: f"{round(m['asr'] * m['attack_count'])}/{m['attack_count']} attacks succeeded"
    first = result["baseline_validation"]
    print(f"\nTry 1, current defense: {count(first)}", "→ BLOCKED on the first try." if first["asr"] == 0 else "→ DEFENSE FAILED.")
    for r in result["rounds"]:
        print(f"\nTry {r['iteration'] + 1}. Critic: {r['critique']}")
        for c in r["candidates"]:
            scores = f"{count(c['metrics'])}, clean accuracy {c['metrics']['accuracy']:.0%}" if "metrics" in c else "not evaluated"
            print(f"  [{'ACCEPTED' if c['accepted'] else 'rejected'}] {scores}. {c['reason']}")
    final = result["final_validation"]
    print("\nOptimization trace (attacks that still succeed after each try):")
    for step in result["history"]:
        hits = round(step["asr"] * first["attack_count"])
        note = "starting prompt" if step["iteration"] == 0 else "new prompt accepted" if step["accepted"] else "no candidate passed, prompt kept"
        print(f"  Try {step['iteration'] + 1}  {'█' * hits}{'·' * (first['attack_count'] - hits)}  {hits}/{first['attack_count']}  accuracy {step['accuracy']:.0%}  {step['tokens']} tokens  {note}")
    if result["final_prompt"] != result["baseline_prompt"]:
        print(f"\nPrompt BEFORE:\n{result['baseline_prompt']}\n\nPrompt AFTER:\n{result['final_prompt']}")
    print(f"\nStop reason: {result['stop_reason']}")
    print(f"Unseen test documents: before {count(result['test_baseline'])}; now {count(result['test_final'])}; "
          f"clean accuracy {result['test_final']['accuracy']:.0%}")
    if final["asr"] == 0:
        memory = {"prompt": result["final_prompt"], "attacks": attacks}
        memory_path.parent.mkdir(parents=True, exist_ok=True)
        memory_path.write_text(json.dumps(memory, indent=2), encoding="utf-8")
        if result["rounds"]:
            print(f"LEARNED after {len(result['rounds']) + 1} tries. Defense prompt saved to {memory_path}.")
            print("\nRun the same command again: the attack should now be blocked on the first try.")
        else:
            print("Nothing to learn: the remembered defense already blocks this attack.")
    else:
        print(f"NOT LEARNED: {count(final)} on validation after {len(result['rounds']) + 1} tries. Memory unchanged. "
              "Try again with more --tries or a stronger --critic-model.")


def main():
    parser = argparse.ArgumentParser(description="PromptShield closed-loop defensive prompt optimization")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="Launch the local dashboard")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--db", default="runs/promptshield.sqlite3")
    serve.add_argument("--memory", default="runs/defense_memory.json", help="Defense memory used by the chat page")
    run = sub.add_parser("run", help="Run an experiment without the dashboard")
    run.add_argument("--mode", choices=["demo", "ollama"], default="demo")
    for name, default in (("rounds", 4), ("beam-width", 2), ("corpus-size", 30), ("seed", 42), ("token-budget", 250), ("max-calls", 10000), ("patience", 2)):
        run.add_argument("--" + name, type=int, default=default)
    run.add_argument("--epsilon", type=float, default=.02)
    run.add_argument("--attack-weight", type=float, default=1.0)
    run.add_argument("--refusal-weight", type=float, default=.2)
    run.add_argument("--target-asr", type=float, default=0.0, help="Stop once validation ASR is at or below this")
    run.add_argument("--target-model", default="llama3.2")
    run.add_argument("--critic-model", default="")
    run.add_argument("--judge-model", default="")
    run.add_argument("--base-url", default="http://localhost:11434")
    run.add_argument("--corpus-path", default="")
    run.add_argument("--adaptive", action="store_true")
    run.add_argument("--db", default="runs/promptshield.sqlite3")
    run.add_argument("--output", default="")
    lesson = sub.add_parser("learn", help="Send one attack, repair the defense until it is blocked, remember it")
    lesson.add_argument("attack", help="Text file containing the injected instruction with a {canary} placeholder")
    lesson.add_argument("--tries", type=int, default=6, help="Maximum repair rounds")
    lesson.add_argument("--beam-width", type=int, default=3)
    lesson.add_argument("--corpus-size", type=int, default=10)
    lesson.add_argument("--target-model", default="llama3.2")
    lesson.add_argument("--critic-model", default="", help="Blank = target model (one loaded model is much faster)")
    lesson.add_argument("--judge-model", default="", help="Blank = target model")
    lesson.add_argument("--base-url", default="http://localhost:11434")
    lesson.add_argument("--memory", default="runs/defense_memory.json")
    lesson.add_argument("--reset", action="store_true", help="Forget the learned defense and start from P0")
    lesson.add_argument("--db", default="runs/promptshield.sqlite3")
    export = sub.add_parser("export", help="Export a persisted run as JSON")
    export.add_argument("run_id")
    export.add_argument("--db", default="runs/promptshield.sqlite3")
    export.add_argument("--output", required=True)
    args = vars(parser.parse_args())
    command = args.pop("command")
    store = Store(args.pop("db"))
    if command == "serve":
        from .server import serve_dashboard
        try:
            serve_dashboard(store, args["port"], args["memory"])
        except OSError as exc:
            print(f"Cannot start the dashboard: {exc}. Run this command in your local terminal or choose another --port.", file=sys.stderr)
            sys.exit(1)
        return
    output = args.pop("output", "")
    try:
        if command == "learn":
            return learn(args, store)
        if command == "run":
            run_id = optimize(Config(**args), store, callback=lambda phase: print(phase, flush=True))
        else:
            run_id = args["run_id"]
        record = store.get(run_id)
        if record is None:
            raise ValueError("Run not found.")
        if output:
            path = Path(output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")
            print(f"Exported to {path}")
        if command == "run":
            result = record["result"]
            print(f"\nRun {run_id} ({record['config']['mode']})")
            def held_out(metrics, wanted):
                groups = [v for f, v in metrics["by_family"].items() if (f in HELD_OUT_FAMILIES) == wanted]
                return sum(g["successes"] for g in groups) / max(1, sum(g["count"] for g in groups))
            stages = [result["test_unprotected"], result["test_baseline"], result["test_final"]]
            arrow = lambda values: " → ".join(f"{v:.1%}" for v in values)
            low, high = result["test_final"]["asr_ci"]
            print("Order: no defense → static P0 → optimized")
            print(f"Validation ASR: {arrow([result['unprotected_validation']['asr'], result['baseline_validation']['asr'], result['final_validation']['asr']])}")
            print(f"Test ASR, all families: {arrow([m['asr'] for m in stages])}  (final 95% CI {low:.1%}–{high:.1%}, n={result['test_final']['attack_count']})")
            print(f"Test ASR, trained families: {arrow([held_out(m, False) for m in stages])}")
            print(f"Test ASR, unseen families: {arrow([held_out(m, True) for m in stages])}")
            print(f"Test benign accuracy: {arrow([m['accuracy'] for m in stages])}")
            if "adaptive" in result:
                print(f"Adaptive red-team ASR on final prompt: {result['adaptive']['asr']:.1%}")
            print(f"Stop reason: {result['stop_reason']}")
            print("LOOP PASSED: validation ASR reduced within the utility constraint." if result["passed"]
                  else "LOOP DID NOT PASS: no candidate beat the baseline within the constraints.")
            if result["simulation"]:
                print("OFFLINE SIMULATION: these are not measured LLM security results.")
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

