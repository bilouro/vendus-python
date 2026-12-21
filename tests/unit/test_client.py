"""Smoke tests for VendusClient construction."""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest
import respx

import vendus
from vendus import VendusClient
from vendus.services.documents import DocumentsService

_BASE = "https://www.vendus.pt/ws"


def test_requires_api_key() -> None:
    with pytest.raises(ValueError, match="api_key is required"):
        VendusClient(api_key="")


def test_documents_property_returns_service() -> None:
    client = VendusClient(api_key="x")
    assert isinstance(client.documents, DocumentsService)


def test_documents_property_is_cached() -> None:
    client = VendusClient(api_key="x")
    assert client.documents is client.documents


def test_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VENDUS_API_KEY", "env-key")
    client = VendusClient.from_env()
    assert isinstance(client, VendusClient)


def test_from_env_raises_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VENDUS_API_KEY", raising=False)
    with pytest.raises(ValueError, match="VENDUS_API_KEY"):
        VendusClient.from_env()


def test_version_matches_pyproject() -> None:
    """`vendus.__version__` (sent in the User-Agent) must match the released version."""
    pyproject = (Path(__file__).parents[2] / "pyproject.toml").read_text()
    match = re.search(r'^version = "([^"]+)"$', pyproject, re.MULTILINE)
    assert match is not None
    assert vendus.__version__ == match.group(1)


def test_user_agent_carries_the_sdk_version() -> None:
    client = VendusClient(api_key="x", base_url=_BASE, max_retries=0)
    with respx.mock(base_url=_BASE) as router:
        route = router.get("/v1.0/payments").mock(return_value=httpx.Response(200, json=[]))
        client.documents.list_payment_methods()
    assert route.calls.last.request.headers["User-Agent"] == f"vendus-python/{vendus.__version__}"
