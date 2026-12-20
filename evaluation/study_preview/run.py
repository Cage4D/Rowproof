"""Run scripted browser checks in disposable preview state. No participant observations."""

import json
import secrets
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import httpx
import uvicorn
from rowproof import study, study_reports
from rowproof.config import Settings
from rowproof.main import create_app


@contextmanager
def serve(root):
    # Never load .env or accept an external origin, key, database or state directory.
    settings = Settings(state_dir=root, cookie_secure=False, live_enabled=False, daily_call_limit=0)
    if not (settings.web_dir / "index.html").is_file():
        raise RuntimeError("Build the web client first with npm --prefix apps/web run build")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(create_app(settings), access_log=False, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            deadline = time.monotonic() + 20
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("Preview server did not start")
                time.sleep(0.02)
            yield sock.getsockname()[1]
        finally:
            server.should_exit = True
            thread.join()


@contextmanager
def original_preview(root):
    """Replay the original two-draft protocol only in these disposable A/B checks."""
    with patch.object(study, "_preview_slot", side_effect=lambda: secrets.randbelow(4)), serve(root) as port:
        yield port


def check_empty(root):
    with closing(sqlite3.connect(study.database(root))) as db:
        saved = db.execute("SELECT count(*) FROM study").fetchone()[0]
    with closing(sqlite3.connect(root / "rowproof.sqlite3")) as db:
        calls = db.execute("SELECT coalesce(sum(calls),0) FROM budget").fetchone()[0]
    if saved or calls:
        raise RuntimeError("Preview changed participant storage or the provider budget")
    return {"participant_rows": saved, "provider_calls": calls}


def summarize(batch):
    # The preview deliberately returns no scores. Check the actual submitted form
    # bodies against the server rubric after the browser exits. Never export them.
    checks = []
    for session in batch["sessions"]:
        tasks = session["tasks"]
        if (
            len(tasks) != 2
            or {t["task"] for t in tasks} != {"A", "B"}
            or {t["tool"] for t in tasks} != {"calculator", "rowproof"}
        ):
            raise ValueError("Expected both tasks and both tools once")
        for order, item in enumerate(tasks, 1):
            answer = study.Answer.model_validate_json(json.dumps(item["body"]))
            score = study_reports.score(item["task"], answer)
            if answer.order != order or not score["correct"]:
                raise ValueError(
                    f"Submission mismatch in {session['path']}, step {order}: {score['error_code']}"
                )
        checks.append(
            {
                "width": session["width"],
                "height": session["height"],
                "path": session["path"],
                "first_task": tasks[0]["task"],
                "first_tool": tasks[0]["tool"],
                "submissions_matching_key": len(tasks),
            }
        )
    if len(checks) != 15 or len({(c["width"], c["path"]) for c in checks}) != 15:
        raise ValueError("Incomplete browser matrix")
    return checks


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        with (
            original_preview(root) as port,
            httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client,
        ):
            url = "/api/v1/study/results"
            before = client.get(url).raise_for_status().json()
            initial = check_empty(root)
            output = subprocess.check_output(
                ["node", str(Path(__file__).with_name("sessions.cjs")), str(port)],
                timeout=360,
            )
            batch = json.loads(output)
            after = client.get(url).raise_for_status().json()
            if before != after:
                raise RuntimeError("Preview changed the grouped study results")
            final = check_empty(root)
    checks = summarize(batch)
    print(
        json.dumps(
            {
                "kind": "Automated browser checks of the study preview.",
                "scope": "Two repeated synthetic exercises. No human performance, time savings or feedback measured.",
                "at": datetime.now(UTC).isoformat(timespec="seconds"),
                "build": before["build"],
                "browser": batch["browser"],
                "before": initial,
                "after": final,
                "grouped_results_unchanged": True,
                "preview_sessions_completed_and_cleared": len(checks),
                "submissions_matching_key": sum(c["submissions_matching_key"] for c in checks),
                "checks": checks,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
