# Copyright 2023-2026 SSH-MITM Dev-Team. All rights reserved.
"""Tests for the GitHub API lookups' authentication (``_github_api_get``).

Anonymous requests count against the IP address's rate limit (60/hour), which
shared CI runners exhaust.  A token raises the limit - and must never reach any
host other than ``api.github.com``.
"""

import json
import urllib.request
from unittest.mock import MagicMock, patch

import pytest

from appimage.ctl._download import _github_api_get

_API_URL = "https://api.github.com/repos/astral-sh/python-build-standalone/releases"


def _call(url: str = _API_URL) -> urllib.request.Request:
    """Run ``_github_api_get`` against a fake response; return the request it sent."""
    response = MagicMock()
    response.read.return_value = json.dumps({"ok": True}).encode()
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    with patch(
        "appimage.ctl._download.urllib.request.urlopen",
        return_value=response,
    ) as urlopen:
        assert _github_api_get(url) == {"ok": True}
    request: urllib.request.Request = urlopen.call_args.args[0]
    return request


@pytest.fixture(autouse=True)
def _no_ambient_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)


def _authorization(request: urllib.request.Request) -> str | None:
    return request.get_header("Authorization")


def test_without_a_token_the_request_is_anonymous() -> None:
    request = _call()

    assert _authorization(request) is None
    assert request.get_header("Accept") == "application/vnd.github+json"
    assert request.get_header("X-github-api-version") == "2022-11-28"


def test_github_token_is_sent_to_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token")

    assert _authorization(_call()) == "Bearer secret-token"


def test_gh_token_is_used_when_github_token_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GH_TOKEN", "gh-cli-token")

    assert _authorization(_call()) == "Bearer gh-cli-token"


def test_github_token_wins_over_gh_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "first")
    monkeypatch.setenv("GH_TOKEN", "second")

    assert _authorization(_call()) == "Bearer first"


def test_an_empty_token_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "")

    assert _authorization(_call()) is None


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/repos/x/y/releases",
        "https://api.github.com.evil.example/repos/x/y/releases",
        "https://github.com/x/y/releases",
        "http://api.github.com/repos/x/y/releases",
    ],
)
def test_the_token_is_only_sent_to_the_github_api_over_https(
    url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token")

    assert _authorization(_call(url)) is None


def test_the_token_does_not_follow_a_redirect_to_another_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token")
    request = _call()
    assert _authorization(request) == "Bearer secret-token"

    redirected = urllib.request.HTTPRedirectHandler().redirect_request(
        request,
        MagicMock(),
        302,
        "Found",
        MagicMock(),
        "https://evil.example/steal",
    )

    assert redirected is not None
    assert redirected.full_url == "https://evil.example/steal"
    assert _authorization(redirected) is None
    assert "secret-token" not in str(redirected.header_items())
