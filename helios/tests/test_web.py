"""The support agents' console (/console): every screen renders from seeded data and the filters work."""

from __future__ import annotations

import re
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from helios.db import Ticket
from helios.main import create_app
from helios.seed import build
from helios.settings import Settings
from sqlalchemy import select


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("helios-web")
    build(path)
    return path


@pytest.fixture(scope="module")
def client(data_dir: Path) -> Iterator[TestClient]:
    app = create_app(Settings(data_dir=data_dir))
    with TestClient(app) as test_client:
        test_client.app_state = app.state  # type: ignore[attr-defined]
        yield test_client


class _TextOf(HTMLParser):
    """Collects the text inside the first element carrying a given data-testid."""

    VOID = {"input", "br", "img", "meta", "link", "hr", "path", "circle", "rect"}

    def __init__(self, testid: str) -> None:
        super().__init__()
        self.testid, self.depth, self.found, self.parts = testid, 0, False, []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.VOID:
            return
        if self.depth:
            self.depth += 1
        elif not self.found and ("data-testid", self.testid) in attrs:
            self.found, self.depth = True, 1

    def handle_endtag(self, tag: str) -> None:
        if self.depth and tag not in self.VOID:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)


def _testid(html: str, testid: str) -> str:
    parser = _TextOf(testid)
    parser.feed(html)
    assert parser.found, f"no element with data-testid={testid}"
    return " ".join("".join(parser.parts).split())


def _ticket_ids(html: str) -> list[int]:
    return [int(n) for n in re.findall(r'href="/console/tickets/(\d+)"', html)]


@pytest.mark.parametrize(
    "path",
    ["/console", "/console/tickets/10001", "/console/accounts/acc_0007", "/console/reports"],
)
def test_screens_render(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert '<main id="main"' in html
    assert "<h1" in html
    assert "/console/static/console.css" in html


def test_stylesheet_is_served(client: TestClient) -> None:
    response = client.get("/console/static/console.css")
    assert response.status_code == 200
    assert "--ink" in response.text


def test_inbox_lists_and_counts(client: TestClient) -> None:
    html = client.get("/console").text
    assert _testid(html, "result-count") == "1–50 of 2,500"
    assert _testid(html, "status-count-all") == "2,500"
    counts = {
        s: int(_testid(html, f"status-count-{s}").replace(",", ""))
        for s in ("open", "pending", "solved", "closed")
    }
    assert sum(counts.values()) == 2500
    assert len(_ticket_ids(html)) == 50
    for header in ("Ticket", "Subject", "Account", "Status", "Priority", "Language", "Updated"):
        assert f">{header}</th>" in html


def test_status_filter_narrows(client: TestClient) -> None:
    html = client.get("/console?status=pending").text
    total = int(_testid(html, "status-count-pending").replace(",", ""))
    assert _testid(html, "result-count").endswith(f"of {total:,}")
    rows = re.findall(r'<td class="col-status">(.*?)</td>', html, re.S)
    assert rows and all("status-pending" in row for row in rows)


def test_priority_account_and_search_filters_narrow(client: TestClient) -> None:
    urgent = client.get("/console?priority=urgent").text
    assert 'class="priority priority-urgent"' in urgent
    assert 'class="priority priority-normal"' not in urgent
    assert int(_testid(urgent, "status-count-all").replace(",", "")) < 2500

    account = client.get("/console?account=acc_0007").text
    assert set(re.findall(r'href="/console/accounts/(acc_\d+)"', account)) == {"acc_0007"}

    search = client.get("/console", params={"q": "refund"}).text
    n = int(_testid(search, "status-count-all").replace(",", ""))
    assert 0 < n < 2500

    by_id = client.get("/console", params={"q": "#10001"}).text
    assert _ticket_ids(by_id) == [10001]


def test_pagination(client: TestClient) -> None:
    page1 = _ticket_ids(client.get("/console").text)
    html = client.get("/console?page=2").text
    assert _testid(html, "result-count") == "51–100 of 2,500"
    assert set(_ticket_ids(html)).isdisjoint(page1)
    assert 'rel="prev"' in html and 'rel="next"' in html


def test_empty_state(client: TestClient) -> None:
    html = client.get("/console", params={"q": "no ticket says this"}).text
    assert "No tickets match these filters" in html
    assert _testid(html, "result-count") == "No tickets"
    assert "Clear filters" in html


def test_ticket_view(client: TestClient) -> None:
    html = client.get("/console/tickets/10001").text
    assert "#10001" in html
    assert '<label for="t-status">Status</label>' in html
    assert '<label for="t-priority">Priority</label>' in html
    assert "Timeline" in html
    assert "Recent orders for" in html
    assert 'class="tag"' in html


def test_status_change_persists(client: TestClient) -> None:
    sessions = client.app_state.sessions  # type: ignore[attr-defined]
    with sessions() as s:
        ticket = s.scalars(select(Ticket).where(Ticket.status == "open").order_by(Ticket.id)).first()
        assert ticket is not None
        ticket_id, before = ticket.id, ticket.updated_at

    response = client.post(
        f"/console/tickets/{ticket_id}", data={"status": "solved", "priority": "high"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == f"/console/tickets/{ticket_id}?updated=1"

    page = client.get(response.headers["location"]).text
    assert "Ticket updated" in _testid(page, "flash")
    assert _testid(page, "ticket-status") == "Solved"

    with sessions() as s:
        saved = s.get(Ticket, ticket_id)
        assert saved is not None
        assert (saved.status, saved.priority) == ("solved", "high")
        assert saved.updated_at > before


def test_invalid_status_is_rejected(client: TestClient) -> None:
    response = client.post("/console/tickets/10002", data={"status": "lost", "priority": "high"})
    assert response.status_code == 422


def test_unknown_ticket_is_a_404_page(client: TestClient) -> None:
    for path in ("/console/tickets/99999", "/console/tickets/not-a-number", "/console/accounts/acc_9999"):
        response = client.get(path)
        assert response.status_code == 404
        assert "was not found" in response.text
        assert "Back to inbox" in response.text


def test_account_view(client: TestClient) -> None:
    html = client.get("/console/accounts/acc_0007").text
    assert "acc_0007" in html
    assert _testid(html, "account-plan") in {"Starter", "Team", "Business"}
    assert "Open and pending tickets" in html
    assert "Recent orders" in html


def test_reports(client: TestClient) -> None:
    html = client.get("/console/reports").text
    for name in ("open", "pending", "urgent", "oldest"):
        assert _testid(html, f"stat-{name}")
    assert "chart-week-12" in html
    for label in ("All tickets by status", "Unresolved by priority", "Oldest open tickets"):
        assert label in html


@pytest.mark.parametrize(
    "path",
    [
        "/console",
        "/console?status=open&priority=urgent",
        "/console/tickets/10001",
        "/console/accounts/acc_0007",
        "/console/reports",
        "/console/tickets/99999",
    ],
)
def test_no_external_urls(client: TestClient, path: str) -> None:
    html = client.get(path).text
    assert not re.search(r"""(?:src|href|action)\s*=\s*["'](?:https?:)?//""", html)
    assert "http://" not in html and "https://" not in html


def test_form_controls_have_labels(client: TestClient) -> None:
    for path in ("/console", "/console/tickets/10001"):
        html = client.get(path).text
        for control_id in re.findall(r'<(?:input|select)[^>]*\bid="([^"]+)"', html):
            assert f'for="{control_id}"' in html, f"{control_id} has no label on {path}"
