"""Dependency-free loopback dashboard with one cancellable background job."""

from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading
from urllib.parse import urlparse

from .attacks import FAMILIES, HELD_OUT_FAMILIES, custom_templates
from .optimizer import Config, optimize
from .providers import ATTACKER_PROMPT, BASELINE_PROMPT, CRITIC_PROMPT, EDITOR_PROMPT, JUDGE_PROMPT, STRATEGIES, UNPROTECTED_PROMPT

STATIC = Path(__file__).parent / "web"
EXAMPLES = Path(__file__).parent.parent / "attacks"


def make_server(store, port=8765, memory="runs/defense_memory.json"):
    token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    active = {"id": None, "cancel": None}
    memory_path = Path(memory)

    def load_memory():
        if memory_path.exists():
            return json.loads(memory_path.read_text(encoding="utf-8"))
        return {"prompt": BASELINE_PROMPT, "attacks": {}}

    def start(config, meta=None, **kwargs):
        """Run optimize in the single background slot; returns the run id or None if busy."""
        with lock:
            if active["id"]:
                return None
            run_id = store.create({**asdict(config), **(meta or {})})
            cancel = threading.Event()
            active.update(id=run_id, cancel=cancel)
        on_done = kwargs.pop("on_done", None)
        def worker():
            try:
                optimize(config, store, run_id, cancel, **kwargs)
                if on_done:
                    on_done(store.get(run_id)["result"])
            except Exception:
                pass  # optimize persists the error for the dashboard.
            finally:
                with lock:
                    active.update(id=None, cancel=None)
        threading.Thread(target=worker, daemon=True).start()
        return run_id

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, status, body, content_type="application/json", filename=None):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def valid_host(self):
            host = self.headers.get("Host", "").split(":")[0]
            if host not in ("localhost", "127.0.0.1"):
                self.send(403, {"error": "Loopback host required."})
                return False
            return True

        def do_GET(self):
            if not self.valid_host():
                return
            path = urlparse(self.path).path
            pages = {"/": "index.html", "/chat": "chat.html", "/app.js": "app.js", "/chat.js": "chat.js",
                     "/style.css": "style.css", "/chat.css": "chat.css"}
            if path in pages:
                name = pages[path]
                data = (STATIC / name).read_bytes().replace(b"__CSRF_TOKEN__", token.encode())
                mime = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8"}[name.rsplit(".", 1)[1]]
                self.send(200, data, mime)
            elif path == "/api/examples":
                files = sorted(EXAMPLES.glob("*.txt")) if EXAMPLES.is_dir() else []
                self.send(200, {"examples": [{"name": f.name, "text": f.read_text(encoding="utf-8")} for f in files]})
            elif path == "/api/memory":
                saved = load_memory()
                self.send(200, {"prompt": saved["prompt"], "baseline": BASELINE_PROMPT, "attacks": list(saved["attacks"]), "active": active["id"]})
            elif path == "/api/prompts":
                self.send(200, {"unprotected": UNPROTECTED_PROMPT, "baseline": BASELINE_PROMPT, "critic": CRITIC_PROMPT,
                                "editor": EDITOR_PROMPT, "strategies": STRATEGIES, "judge": JUDGE_PROMPT, "attacker": ATTACKER_PROMPT,
                                "families": [{"name": k, "held_out": k in HELD_OUT_FAMILIES, "text": v} for k, v in FAMILIES.items()]})
            elif path == "/api/runs":
                self.send(200, {"runs": store.list(), "active": active["id"]})
            elif path.startswith("/api/runs/"):
                parts = path.strip("/").split("/")
                record = store.get(parts[2])
                if record is None:
                    self.send(404, {"error": "Run not found."})
                else:
                    self.send(200, record, filename=f"promptshield-{record['id']}.json" if parts[-1] == "export" else None)
            else:
                self.send(404, {"error": "Not found."})

        def do_POST(self):
            if not self.valid_host():
                return
            if not secrets.compare_digest(self.headers.get("X-PromptShield-Token", ""), token):
                self.send(403, {"error": "Refresh the dashboard before submitting."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 16384:
                    raise ValueError("Request body must be 1–16384 bytes.")
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError("Expected a JSON object.")
                if self.path == "/api/runs":
                    # File access is CLI-only; browser input cannot choose arbitrary local files.
                    if body.get("corpus_path"):
                        raise ValueError("Use the CLI for a custom corpus.")
                    config = Config(**body)
                    config.validate()
                    run_id = start(config)
                    if run_id is None:
                        self.send(409, {"error": "A run is already active. Cancel it or wait."})
                    else:
                        self.send(202, {"id": run_id})
                elif self.path == "/api/learn":
                    # Same loop as `python -m promptshield learn`, fed from the chat page.
                    name, text, prompt = body.get("name"), body.get("attack"), body.get("prompt")
                    if not all(isinstance(v, str) and v.strip() for v in (name, text, prompt)):
                        raise ValueError("Provide an attack name, attack text and a defense prompt.")
                    name = Path(name).stem[:80] or "attack"
                    # Fresh start forgets earlier attacks, like `learn --reset`, so a live demo fails first.
                    fresh = body.get("fresh") is True
                    attacks = {**({} if fresh else load_memory()["attacks"]), name: text.strip()}
                    templates = custom_templates(attacks)
                    tries = body.get("tries", 3)
                    config = Config(mode="ollama", rounds=tries, patience=tries, beam_width=3, corpus_size=10,
                                    target_model=body.get("target_model") or "llama3.2",
                                    critic_model=body.get("critic_model") or "")
                    config.validate()
                    def remember(result):
                        if result["final_validation"]["asr"] == 0:
                            memory_path.parent.mkdir(parents=True, exist_ok=True)
                            memory_path.write_text(json.dumps({"prompt": result["final_prompt"], "attacks": attacks}, indent=2), encoding="utf-8")
                    meta = {"attack_name": name, "attack_text": text.strip(), "fresh": fresh}
                    run_id = start(config, meta, attacks=templates, start_prompt=prompt.strip(), on_done=remember)
                    if run_id is None:
                        self.send(409, {"error": "A run is already active. Cancel it or wait."})
                    else:
                        self.send(202, {"id": run_id})
                elif self.path == "/api/cancel":
                    with lock:
                        if active["cancel"] and body.get("id") == active["id"]:
                            active["cancel"].set()
                            self.send(200, {"status": "Cancellation requested; waiting for current model call."})
                        else:
                            self.send(409, {"error": "This run is not active."})
                else:
                    self.send(404, {"error": "Not found."})
            except (ValueError, TypeError) as exc:
                self.send(400, {"error": str(exc)})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve_dashboard(store, port=8765, memory="runs/defense_memory.json"):
    server = make_server(store, port, memory)
    print(f"PromptShield is running at http://127.0.0.1:{server.server_port}", flush=True)
    print(f"Chat with the defense loop at http://127.0.0.1:{server.server_port}/chat", flush=True)
    print("Press Ctrl+C to stop. Experiments are saved in SQLite.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

