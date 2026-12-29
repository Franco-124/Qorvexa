"""From a new installation to the first trace, as a user does it.

`docker/test-compose.sh` starts the platform and gives its addresses and admin in the environment.
"""

import os
import re
import secrets
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import BrowserContext, ConsoleMessage, Page, expect, sync_playwright

from fake_openai import fake_openai

DASHBOARD = os.environ["QORVEXA_E2E_DASHBOARD"]
API = os.environ["QORVEXA_E2E_API"]
# gpt-5.4-mini, per million: 800 input at $0.75, 200 cached at $0.075 and 500 output at $4.50.
COST = "0.0028650000"


@pytest.fixture
def context() -> Iterator[BrowserContext]:
    with sync_playwright() as playwright:
        # The Chrome of the machine, so nothing has to be downloaded.
        browser = playwright.chromium.launch(channel="chrome")
        yield browser.new_context(base_url=DASHBOARD)
        browser.close()


def _log_in(page: Page) -> None:
    page.goto("/")
    page.get_by_label("Email").fill(os.environ["QORVEXA_E2E_EMAIL"])
    page.get_by_label("Password").fill(os.environ["QORVEXA_E2E_PASSWORD"])
    page.get_by_role("button", name="Log in").click()
    page.wait_for_url(lambda url: "/login" not in url)


def _create_project(page: Page, name: str) -> None:
    page.goto("/settings/projects")
    page.get_by_label("Name").fill(name)
    page.get_by_role("button", name="Create project").click()
    expect(page.get_by_label("Project", exact=True).locator("option:checked")).to_have_text(name)


def _create_key(page: Page) -> str:
    page.get_by_role("link", name="API keys").click()
    # Both pages have a field "Name", so wait for the new one.
    expect(page.get_by_role("button", name="Create key")).to_be_visible()
    page.get_by_label("Name").fill("e2e")
    page.get_by_role("button", name="Create key").click()
    # The whole secret, and not the examples or the prefix that the page also shows.
    return page.get_by_text(re.compile(r"^qvx_\w+_[\w-]{20,}$")).inner_text()


def _run_agent(key: str) -> None:
    with fake_openai() as provider:
        subprocess.run(
            [sys.executable, Path(__file__).with_name("agent.py")],
            env={
                **os.environ,
                "QORVEXA_API_KEY": key,
                "QORVEXA_ENDPOINT": API,
                "OPENAI_BASE_URL": provider,
                "OPENAI_API_KEY": "not-a-real-key",
            },
            check=True,
            timeout=30,
        )


def _traces(context: BrowserContext, project: str) -> list[dict[str, Any]]:
    """What the API has for a project, with the session of the browser."""
    projects = context.request.get("/api/v1/projects").json()["data"]
    project_id = next(row["id"] for row in projects if row["name"] == project)
    response = context.request.get("/api/v1/traces", params={"project_id": project_id})
    data: list[dict[str, Any]] = response.json()["data"]
    return data


def test_the_first_trace_of_an_application_is_in_the_api_and_the_dashboard(
    context: BrowserContext,
) -> None:
    run = secrets.token_hex(3)  # the test can run again on the same installation
    support, other = f"Support {run}", f"Other {run}"
    page = context.new_page()
    # The console also has what the Content Security Policy blocks.
    console: list[ConsoleMessage] = []
    page.on("console", console.append)
    _log_in(page)
    _create_project(page, other)
    _create_project(page, support)
    started = time.monotonic()
    _run_agent(_create_key(page))

    (trace,) = _traces(context, support)
    assert trace["name"] == "answer-question"
    assert (trace["status"], trace["span_count"], trace["llm_call_count"]) == ("success", 3, 1)
    assert (trace["tokens"]["input"], trace["tokens"]["output"]) == (1000, 500)
    assert trace["cost"]["amount"] == COST
    assert trace["cost"]["complete"] is True
    assert 0 < trace["duration_ms"] < (time.monotonic() - started) * 1000
    assert _traces(context, other) == []

    page.get_by_role("link", name="Overview").click()
    expect(page.get_by_text("Total cost").locator("..")).to_contain_text("$0.00287")
    page.get_by_role("link", name="Traces", exact=True).click()
    page.get_by_role("link", name="answer-question").click()
    spans = page.get_by_role("region", name="Spans").get_by_role("button")
    expect(spans).to_have_count(3)
    expect(spans.nth(1)).to_contain_text("search-orders")
    spans.nth(2).click()
    selected = page.get_by_role("region", name="Selected span")
    expect(selected).to_contain_text("gpt-5.4-mini")
    expect(selected).to_contain_text("$0.002865 (calculated)")
    # Prompts are only stored when both the SDK and the project allow it (ADR 0008).
    expect(page.get_by_text("Where is my order?")).to_have_count(0)

    for name in ("Models", "Agents", "Workflows", "Settings", "General", "Account", "Pricing"):
        link = page.get_by_role("link", name=name, exact=True)
        link.click()
        expect(link).to_have_attribute("aria-current", "page")
        page.reload()
        expect(page.get_by_role("heading", level=1)).to_be_visible()
    assert [message.text for message in console if message.type == "error"] == []
