"""Take the pictures of README.md, with invented data in a new installation.

Usage: docker/test-compose.sh uv run --project e2e python e2e/screenshots.py
The animation needs ffmpeg.
"""

import os
import random
import subprocess
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from playwright.sync_api import Page, sync_playwright

DASHBOARD = os.environ["QORVEXA_E2E_DASHBOARD"]
API = f"{os.environ['QORVEXA_E2E_API']}/api/v1"
LOGIN = {
    "email": os.environ["QORVEXA_E2E_EMAIL"],
    "password": os.environ["QORVEXA_E2E_PASSWORD"],
}
TARGET = Path(__file__).parents[1] / "assets/screenshots"
SIZE = {"width": 1280, "height": 800}
HOURS = 20
ERROR = {"type": "APITimeoutError", "message": "Request timed out."}
# The steps of one execution: name, kind, agent, parent, start and duration in ms, and the call.
STEPS: list[tuple[str, str, str, int | None, int, int, tuple[str, str, int, int] | None]] = [
    ("answer-customer", "trace", "planner", None, 0, 6400, None),
    ("plan", "llm", "planner", 0, 20, 900, ("openai", "gpt-5.4-mini", 1200, 180)),
    ("research", "agent", "researcher", 0, 950, 2700, None),
    ("search-orders", "tool", "researcher", 2, 980, 340, None),
    ("find-policy", "retrieval", "researcher", 2, 1000, 520, None),
    ("summarize", "llm", "researcher", 2, 1550, 2050, ("openai", "gpt-5.4", 5400, 420)),
    ("write", "agent", "writer", 0, 3700, 2650, None),
    ("draft-answer", "llm", "writer", 6, 3720, 2600, ("anthropic", "claude-sonnet-5-6", 3100, 640)),
]


def _execution(rng: random.Random, start: datetime) -> list[dict[str, Any]]:
    """One trace. Some fail in the last call."""
    trace_id = f"{rng.getrandbits(128) or 1:032x}"
    ids = [f"{rng.getrandbits(64) or 1:016x}" for _ in STEPS]
    speed, size, fails = rng.uniform(0.6, 1.5), rng.uniform(0.5, 1.8), rng.random() < 0.06
    spans = []
    for index, (name, kind, agent, parent, offset, duration, call) in enumerate(STEPS):
        begin = start + timedelta(milliseconds=offset * speed)
        failed = fails and name in {"answer-customer", "write", "draft-answer"}
        span: dict[str, Any] = {
            "event_type": "span",
            "event_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            "trace_id": trace_id,
            "span_id": ids[index],
            "parent_span_id": None if parent is None else ids[parent],
            "kind": kind,
            "name": name,
            "start_time": begin.isoformat(),
            "end_time": (begin + timedelta(milliseconds=duration * speed)).isoformat(),
            "duration_ms": round(duration * speed, 1),
            "status": "error" if failed else "success",
            "error": ERROR if failed else None,
            "agent_name": agent,
            "workflow_name": "customer-support",
            "environment": "production",
            "metadata": {"channel": rng.choice(["chat", "email"])} if parent is None else {},
        }
        if call:
            provider, model, tokens_in, tokens_out = call
            usage = {
                "input_tokens": int(tokens_in * size),
                "output_tokens": int(tokens_out * size),
                "cached_input_tokens": int(tokens_in * size * 0.3),
            }
            span["llm"] = {
                "provider": provider,
                "model": model,
                "usage": None if failed else usage,
            }
        spans.append(span)
    return spans


def _seed() -> None:
    rng = random.Random(7)  # noqa: S311 - invented data, equal in every run
    headers = {"X-Qorvexa-CSRF": "1", "Origin": DASHBOARD}
    with httpx.Client(headers=headers, timeout=30) as admin:
        admin.post(f"{API}/auth/login", json=LOGIN).raise_for_status()
        project = admin.post(f"{API}/projects", json={"name": "Support"}).raise_for_status().json()
        path = f"{API}/projects/{project['id']}/keys"
        secret = admin.post(path, json={"name": "demo"}).raise_for_status().json()["secret"]
    now = datetime.now(UTC)
    starts = [now - timedelta(minutes=1 + HOURS * 60 * rng.random() ** 1.3) for _ in range(400)]
    records = [span for start in starts for span in _execution(rng, start)]
    with httpx.Client(headers={"Authorization": f"Bearer {secret}"}, timeout=30) as sdk:
        for first in range(0, len(records), 400):
            batch = {
                "schema_version": 1,
                "sdk": {"name": "qorvexa-python", "version": "0.1.0"},
                "records": records[first : first + 400],
            }
            answer = sdk.post(f"{API}/events/batch", json=batch).raise_for_status().json()
            if answer["rejected"]:
                raise SystemExit(f"Rejected: {answer['rejected'][:2]}")


def _frame(page: Page, frames: Path) -> None:
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(600)  # the charts finish their first drawing
    page.screenshot(path=frames / f"{len(list(frames.iterdir()))}.png")


def _take(page: Page, frames: Path) -> None:
    page.goto(f"{DASHBOARD}/")
    page.get_by_label("Email").fill(LOGIN["email"])
    page.get_by_label("Password").fill(LOGIN["password"])
    page.get_by_role("button", name="Log in").click()
    page.wait_for_url(lambda url: "/login" not in url)
    page.goto(f"{DASHBOARD}/projects/support/overview")
    _frame(page, frames)
    page.get_by_role("link", name="Agents").click()
    page.wait_for_url("**/agents*")
    _frame(page, frames)
    page.get_by_role("link", name="Traces").click()
    page.wait_for_url("**/traces*")
    _frame(page, frames)
    page.get_by_role("link", name="answer-customer").first.click()
    page.wait_for_url("**/traces/*")
    page.get_by_text("draft-answer").first.click()
    _frame(page, frames)
    page.screenshot(path=TARGET / "trace.png")


def _animate(frames: Path) -> None:
    look = "scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse"
    command = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", "0.5", "-i", "%d.png"]
    command += ["-vf", look, str(TARGET / "demo.gif")]
    subprocess.run(command, cwd=frames, check=True)


def main() -> None:
    _seed()
    TARGET.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(viewport=SIZE, color_scheme="dark")  # type: ignore[arg-type]
        _take(page, Path(folder))
        browser.close()
        _animate(Path(folder))


if __name__ == "__main__":
    main()
