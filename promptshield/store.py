"""Local SQLite run and candidate lineage store."""

from datetime import datetime, timezone
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import uuid


class Store:
    def __init__(self, path="runs/promptshield.sqlite3"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, created TEXT NOT NULL, status TEXT NOT NULL,
                    config TEXT NOT NULL, result TEXT NOT NULL, error TEXT);
                CREATE TABLE IF NOT EXISTS versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
                    iteration INTEGER NOT NULL, parent_id INTEGER,
                    prompt TEXT NOT NULL, tokens INTEGER NOT NULL,
                    accepted INTEGER NOT NULL, reason TEXT NOT NULL, metrics TEXT NOT NULL);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self, config):
        run_id = uuid.uuid4().hex[:12]
        with self.connect() as db:
            db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?, NULL)",
                       (run_id, datetime.now(timezone.utc).isoformat(), "running", json.dumps(config), "{}"))
        return run_id

    def update(self, run_id, result, status="running", error=None):
        with self.connect() as db:
            db.execute("UPDATE runs SET result=?, status=?, error=? WHERE id=?",
                       (json.dumps(result), status, error, run_id))

    def version(self, run_id, iteration, parent_id, prompt, tokens, accepted, reason, metrics):
        with self.connect() as db:
            cursor = db.execute("INSERT INTO versions (run_id,iteration,parent_id,prompt,tokens,accepted,reason,metrics) VALUES (?,?,?,?,?,?,?,?)",
                (run_id, iteration, parent_id, prompt, tokens, int(accepted), reason, json.dumps(metrics)))
            return cursor.lastrowid

    def get(self, run_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["config"] = json.loads(result["config"])
            result["result"] = json.loads(result["result"])
            result["versions"] = [dict(v) for v in db.execute("SELECT * FROM versions WHERE run_id=? ORDER BY id", (run_id,))]
            for version in result["versions"]:
                version["metrics"] = json.loads(version["metrics"])
            return result

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT id,created,status,config,error FROM runs ORDER BY created DESC LIMIT 100")]

