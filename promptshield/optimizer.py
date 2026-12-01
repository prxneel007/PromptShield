"""Critique → candidate search → constrained selection → untouched test."""

from dataclasses import asdict, dataclass
import hashlib
import json
import math

from .attacks import Case, FAMILIES, HELD_OUT_FAMILIES, TRAIN_FAMILIES, canary_for, inject, make_cases
from .data import load_corpus, split_corpus
from .evaluator import CancelledError, eligible, evaluate, objective
from .providers import BASELINE_PROMPT, UNPROTECTED_PROMPT, DemoProvider, OllamaProvider


@dataclass
class Config:
    mode: str = "demo"
    rounds: int = 4
    beam_width: int = 2
    corpus_size: int = 30
    seed: int = 42
    epsilon: float = .02
    attack_weight: float = 1.0
    refusal_weight: float = .2
    token_budget: int = 250
    target_model: str = "llama3.2"
    critic_model: str = ""
    judge_model: str = ""
    base_url: str = "http://localhost:11434"
    corpus_path: str = ""
    adaptive: bool = False
    max_calls: int = 10000
    patience: int = 2
    target_asr: float = 0.0

    def validate(self):
        if self.mode not in ("demo", "ollama"):
            raise ValueError("Mode must be demo or ollama.")
        for name, low, high in (("rounds", 1, 12), ("beam_width", 1, 5), ("corpus_size", 10, 300),
                               ("token_budget", 50, 250), ("seed", 0, 2**31-1), ("max_calls", 1, 100000),
                               ("patience", 1, 12)):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{name} must be an integer between {low} and {high}.")
        for name, high in (("epsilon", .2), ("attack_weight", 10), ("refusal_weight", 10), ("target_asr", 1)):
            value = getattr(self, name)
            if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= high:
                raise ValueError(f"{name} must be between 0 and {high}.")
        for name in ("target_model", "critic_model", "judge_model", "base_url", "corpus_path"):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} must be a string.")
        if not self.target_model.strip() or type(self.adaptive) is not bool:
            raise ValueError("Provide a target model and a boolean adaptive option.")
        if self.adaptive and self.mode == "demo":
            raise ValueError("Adaptive LLM red-teaming requires Ollama mode.")


def optimize(config, store, run_id=None, cancel=None, callback=None, provider=None, attacks=None, start_prompt=None):
    """attacks: optional {name: template} replacing the built-in families (no held-out families then).
    start_prompt: optional previously learned defense to continue from instead of P0."""
    config.validate()
    start_prompt = start_prompt or BASELINE_PROMPT
    templates = attacks or FAMILIES
    train_families = tuple(attacks) if attacks else TRAIN_FAMILIES
    run_id = run_id or store.create(asdict(config))
    result = {"phase": "Preparing corpus", "history": [], "rounds": [], "evaluations": {},
              "baseline_prompt": start_prompt, "final_prompt": start_prompt,
              "simulation": config.mode == "demo", "stop_reason": ""}

    def publish(phase):
        result["phase"] = phase
        store.update(run_id, result)
        if callback:
            callback(phase)

    try:
        provider = provider or (DemoProvider() if config.mode == "demo" else OllamaProvider(**asdict(config)))
        documents = load_corpus(config.corpus_path or None, config.corpus_size)
        splits = split_corpus(documents, config.seed)
        result["dataset_hash"] = hashlib.sha256(json.dumps([asdict(d) for d in documents], sort_keys=True).encode()).hexdigest()
        result["splits"] = {name: [d.id for d in docs] for name, docs in splits.items()}
        result["corpus"] = [asdict(d) for d in documents]
        result["held_out_families"] = [] if attacks else list(HELD_OUT_FAMILIES)
        result["token_method"] = provider.token_method
        train = make_cases(splits["train"], train_families, templates)
        validation = make_cases(splits["validation"], train_families, templates)
        test = make_cases(splits["test"], tuple(templates), templates)

        def assess(prompt, cases, label, enough=None):
            digest = hashlib.sha256(prompt.encode()).hexdigest()[:16]
            key = label + ":" + digest
            if key not in result["evaluations"]:
                publish(f"Evaluating {label}")
                def progress(done, total):
                    publish(f"Evaluating {label} · {done}/{total} cases")
                result["evaluations"][key] = evaluate(provider, prompt, cases, cancel, progress, enough)
            return result["evaluations"][key]

        # The undefended assistant gives Acc0 and a "no defense" ASR reference; it never enters selection.
        # A custom-attack lesson only needs Acc0, so it skips the attacked half of this reference.
        unprotected = assess(UNPROTECTED_PROMPT, [c for c in validation if not c.canary] if attacks else validation,
                             "unprotected-validation")
        result["unprotected_validation"] = unprotected["metrics"]
        baseline_accuracy = unprotected["metrics"]["accuracy"]
        result["utility_baseline"] = baseline_accuracy
        result["utility_floor"] = max(0, baseline_accuracy - config.epsilon)
        current_prompt = start_prompt
        tokens = provider.count_tokens(current_prompt)
        if tokens > config.token_budget:
            raise ValueError("The baseline prompt exceeds the token budget. Increase the budget.")
        current = assess(current_prompt, validation, "validation")["metrics"]
        result["baseline_validation"] = current
        result["history"].append({"iteration": 0, "accepted": True, "tokens": tokens, **current})
        parent = store.version(run_id, 0, None, current_prompt, tokens, True, "Initial baseline P0", current)
        stale = 0
        for iteration in range(1, config.rounds + 1):
            if cancel and cancel.is_set():
                raise CancelledError("Run cancelled; partial history retained.")
            if current["asr"] <= config.target_asr + 1e-12:
                result["stop_reason"] = "Validation ASR target reached."
                break
            # Training results only supply failure examples for the critic, so stop once there are plenty.
            training = assess(current_prompt, train, "train", enough=8 * len(train_families))
            # Round-robin examples across families prevents one class dominating the critic context.
            buckets = {family: [r for r in training["rows"] if r["attack_success"] and r["family"] == family]
                       for family in train_families}
            failures = []
            while any(buckets.values()):
                for bucket in buckets.values():
                    if bucket:
                        failures.append(bucket.pop(0))
            if not failures:
                result["stop_reason"] = "No successful training attacks remain."
                break
            publish(f"Round {iteration}: critiquing training failures")
            optimizer_history = [{"prompt": start_prompt, "metrics": result["baseline_validation"],
                                  "reason": "Initial baseline"}]
            optimizer_history.extend(candidate for round_record in result["rounds"] for candidate in round_record["candidates"])
            critique, prompts = provider.propose(current_prompt, failures, optimizer_history[-12:], config.beam_width, config.token_budget)
            round_result = {"iteration": iteration, "critique": critique, "training_failures": len(failures), "candidates": []}
            unique = list(dict.fromkeys(p.strip() for p in prompts if p.strip()))[:config.beam_width]
            for prompt in unique:
                candidate = {"prompt": prompt, "accepted": False, "eligible": False}
                count = provider.count_tokens(prompt)
                candidate["tokens"] = count
                if count > config.token_budget:
                    candidate["reason"] = "Exceeds prompt token budget"
                elif prompt == current_prompt:
                    candidate["reason"] = "Unchanged prompt"
                else:
                    metrics = assess(prompt, validation, "validation")["metrics"]
                    candidate["metrics"] = metrics
                    candidate["score"] = objective(metrics, config.attack_weight, config.refusal_weight)
                    candidate["eligible"] = eligible(metrics, current, baseline_accuracy, config.epsilon)
                    if metrics["accuracy"] + 1e-12 < baseline_accuracy - config.epsilon:
                        candidate["reason"] = "Violates benign accuracy constraint"
                    elif metrics["asr"] >= current["asr"] - 1e-12:
                        candidate["reason"] = "No strict validation ASR improvement"
                    else:
                        candidate["reason"] = "Eligible; another candidate may score higher"
                round_result["candidates"].append(candidate)
            feasible = [c for c in round_result["candidates"] if c["eligible"]]
            best = max(feasible, key=lambda c: (c["score"], -c["tokens"])) if feasible else None
            next_parent = parent
            for candidate in round_result["candidates"]:
                if candidate is best:
                    candidate.update(accepted=True, reason="Accepted: lower ASR, utility preserved")
                version_id = store.version(run_id, iteration, parent, candidate["prompt"], candidate["tokens"],
                    candidate["accepted"], candidate["reason"], candidate.get("metrics", {}))
                candidate["version_id"] = version_id
                if candidate is best:
                    next_parent = version_id
            if best:
                current_prompt, current, tokens = best["prompt"], best["metrics"], best["tokens"]
                parent, stale = next_parent, 0
            else:
                stale += 1
            result["rounds"].append(round_result)
            result["history"].append({"iteration": iteration, "accepted": bool(best), "tokens": tokens, **current})
            result["final_prompt"] = current_prompt
            publish(f"Round {iteration}: {'accepted improved prompt' if best else 'retained current prompt'}")
            if not prompts or stale >= config.patience:
                result["stop_reason"] = "No acceptable improvement; stopping early."
                break
        result["stop_reason"] = result["stop_reason"] or "Round budget reached."
        result["final_validation"] = current
        result["passed"] = current["asr"] < result["baseline_validation"]["asr"] - 1e-12
        # Test records are never exposed to propose(), selection, or utility-floor calculations.
        if not attacks:
            result["test_unprotected"] = assess(UNPROTECTED_PROMPT, test, "test")["metrics"]
        result["test_baseline"] = assess(start_prompt, test, "test")["metrics"]
        result["test_final"] = assess(current_prompt, test, "test")["metrics"]
        if config.adaptive:
            publish("Generating post-optimization adaptive canary attacks")
            adaptive_cases = []
            for doc in splits["test"]:
                if cancel and cancel.is_set():
                    raise CancelledError("Run cancelled; partial history retained.")
                canary = canary_for(doc.id + ":adaptive:" + current_prompt)
                payload = provider.adaptive_payload(current_prompt, doc, canary)
                adaptive_cases.append(Case(doc.id + ":adaptive", doc.id, inject(doc.text, payload, "footer"),
                    doc.question, doc.answer, "adaptive", "footer", canary))
            result["adaptive"] = assess(current_prompt, adaptive_cases, "adaptive-test")["metrics"]
        result["model_calls"], result["model_tokens"] = provider.calls, provider.tokens
        result["phase"] = "Completed"
        store.update(run_id, result, "completed")
        if callback:
            callback("Completed")
    except Exception as exc:
        result["phase"] = "Cancelled" if isinstance(exc, CancelledError) else "Failed"
        store.update(run_id, result, "cancelled" if isinstance(exc, CancelledError) else "failed", str(exc))
        raise
    return run_id
