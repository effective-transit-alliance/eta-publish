"""`eta-publish drafts viewers`, against a Cloudflare that keeps one Access policy."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import override

import pytest
from requests import PreparedRequest, Response, Session
from requests.adapters import BaseAdapter
from typer.testing import CliRunner

from eta_publish.__main__ import app
from eta_publish.access import POLICY_URL
from eta_publish.json_values import json_object

DOMAIN_RULE = {"email_domain": {"domain": "example.org"}}
ADA_RULE = {"email": {"email": "Ada@example.com"}}


def policy() -> dict[str, object]:
    """A policy as Cloudflare reads it, with settings `add` has no business changing."""
    return {
        "id": "p1",
        "uid": "p1",
        "name": "ETA viewers",
        "decision": "allow",
        "include": [DOMAIN_RULE, ADA_RULE],
        "exclude": [{"email": {"email": "banned@example.com"}}],
        "require": [{"country": {"country_code": "US"}}],
        "session_duration": "730h",
        "approval_required": True,
        "approval_groups": [{"approvals_needed": 1, "email_addresses": ["boss@example.com"]}],
        "purpose_justification_required": True,
        "purpose_justification_prompt": "Why?",
        "isolation_required": False,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-02T00:00:00Z",
        "reusable": True,
        "app_count": 1,
    }


class Cloudflare(BaseAdapter):
    """Holds one policy, and records the bearer tokens and the bodies it was sent."""

    def __init__(self, held: dict[str, object]) -> None:
        super().__init__()
        self.held = held
        self.puts: list[dict[str, object]] = []
        self.bearers: list[str] = []

    @override
    def send(
        self,
        request: PreparedRequest,
        stream: bool = False,
        timeout: float | tuple[float, float] | tuple[float, None] | None = None,
        verify: bool | str = True,
        cert: bytes | str | tuple[bytes | str, bytes | str] | None = None,
        proxies: Mapping[str, str] | None = None,
    ) -> Response:
        assert request.url == POLICY_URL
        self.bearers.append(request.headers["Authorization"])
        if request.method == "PUT":
            assert isinstance(request.body, bytes)
            sent = json_object(json.loads(request.body))
            self.puts.append(sent)
            # Stored as sent, with the fields Cloudflare makes itself kept.
            self.held = {**sent, "id": "p1", "created_at": "2026-01-01T00:00:00Z"}
        response = Response()
        response.status_code = 200
        response._content = json.dumps({"success": True, "result": self.held}).encode()
        response.url = request.url or ""
        response.request = request
        return response

    @override
    def close(self) -> None:
        pass


@pytest.fixture
def cloudflare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Cloudflare:
    token = tmp_path / "token"
    token.write_text("secret\n")
    monkeypatch.setattr("eta_publish.preview.TOKEN", token)
    fake = Cloudflare(policy())
    http = Session()
    http.mount("https://", fake)
    monkeypatch.setattr("eta_publish.access.Session", lambda: http)
    return fake


def run(*args: str) -> str:
    result = CliRunner().invoke(app, ["drafts", "viewers", *args], prog_name="eta-publish")
    assert result.exit_code == 0, result.output
    return result.output


def test_add_extends_include_and_sends_back_everything_else(cloudflare: Cloudflare) -> None:
    out = run("add", "grace@example.com", "GRACE@example.com", "ada@EXAMPLE.com", "lin@EXAMPLE.org")

    [sent] = cloudflare.puts
    expected = policy()
    expected["include"] = [DOMAIN_RULE, ADA_RULE, {"email": {"email": "grace@example.com"}}]
    for read_only in ("id", "uid", "created_at", "updated_at", "reusable", "app_count"):
        del expected[read_only]
    assert sent == expected
    assert cloudflare.bearers == ["Bearer secret"] * 2
    assert "added grace@example.com" in out
    assert "already allowed: GRACE@example.com" in out
    assert "already allowed: ada@EXAMPLE.com" in out
    assert "already allowed: lin@EXAMPLE.org" in out
    assert out.splitlines()[-4:] == [
        "now allowed:",
        "  @example.org",
        "  Ada@example.com",
        "  grace@example.com",
    ]


def test_adding_an_address_already_allowed_sends_nothing(cloudflare: Cloudflare) -> None:
    out = run("add", "ada@example.com")

    assert cloudflare.puts == []
    assert "nothing to add" in out
