"""Document-level notes ("Observações") on FT / FR / FS.

The request field is ``notes``; Vendus stores it as the document's
``observations`` and returns it on ``GET /documents/{id}``. These tests assert
the exact wire body (sync and async) and the read-back parsing.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
import respx

from vendus import DocumentItem, DocumentMode, Payment, TaxCategory, VendusClient
from vendus.services.documents import (
    _build_invoice_body,
    _build_invoice_receipt_body,
    _build_simplified_invoice_body,
    _parse_document,
)

_BASE = "https://www.vendus.pt/ws"
_NOTES = "ADSE 123456789\nPhysiotherapy codes: 5021, 5022"


@pytest.fixture
def vendus() -> VendusClient:
    return VendusClient(api_key="test-key", base_url=_BASE, max_retries=0)


@pytest.fixture
def items() -> list[DocumentItem]:
    return [
        DocumentItem(
            description="Physiotherapy session",
            quantity=Decimal("1"),
            unit_price=Decimal("10"),
            tax_category=TaxCategory.NORMAL,
        ),
    ]


@pytest.fixture
def payments() -> list[Payment]:
    return [Payment(method_id=1, amount=Decimal("10"))]


def _ok(doc_type: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": 1,
            "type": doc_type,
            "number": f"{doc_type} 2026/1",
            "amount_gross": "10.00",
            "amount_net": "8.13",
        },
    )


def _sent_body(route: respx.Route) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(route.calls.last.request.content)
    return body


class TestNotesInBody:
    """The builders attach ``notes`` only when there is text to send."""

    def test_omitted_by_default(self, items: list[DocumentItem], payments: list[Payment]) -> None:
        assert "notes" not in _build_invoice_body(1, items, None, None)
        assert "notes" not in _build_invoice_receipt_body(1, items, payments, None, None)
        assert "notes" not in _build_simplified_invoice_body(1, items, payments, None, None)

    def test_invoice_body_carries_notes(self, items: list[DocumentItem]) -> None:
        body = _build_invoice_body(1, items, None, None, notes=_NOTES)
        assert body["notes"] == _NOTES
        # A document-level field — never mixed into the line items.
        assert body["items"][0]["title"] == "Physiotherapy session"
        assert "notes" not in body["items"][0]

    def test_invoice_receipt_body_carries_notes(
        self, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        body = _build_invoice_receipt_body(1, items, payments, None, None, notes=_NOTES)
        assert body["type"] == "FR"
        assert body["notes"] == _NOTES

    def test_simplified_invoice_body_carries_notes(
        self, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        body = _build_simplified_invoice_body(1, items, payments, None, None, notes=_NOTES)
        assert body["type"] == "FS"
        assert body["notes"] == _NOTES

    def test_inner_line_breaks_are_preserved(self, items: list[DocumentItem]) -> None:
        body = _build_invoice_body(1, items, None, None, notes="line one\nline two")
        assert body["notes"] == "line one\nline two"

    def test_outer_whitespace_is_trimmed(self, items: list[DocumentItem]) -> None:
        body = _build_invoice_body(1, items, None, None, notes="  \n ADSE 123 \n ")
        assert body["notes"] == "ADSE 123"

    @pytest.mark.parametrize("blank", ["", "   ", "\n", " \t\n "])
    def test_blank_notes_are_left_out(
        self, items: list[DocumentItem], payments: list[Payment], blank: str
    ) -> None:
        assert "notes" not in _build_invoice_body(1, items, None, None, notes=blank)
        assert "notes" not in _build_invoice_receipt_body(
            1, items, payments, None, None, notes=blank
        )
        assert "notes" not in _build_simplified_invoice_body(
            1, items, payments, None, None, notes=blank
        )

    def test_notes_do_not_disturb_other_optional_fields(self, items: list[DocumentItem]) -> None:
        body = _build_invoice_body(
            1, items, None, "order-42", mode=DocumentMode.TESTS, notes=_NOTES
        )
        assert body["external_reference"] == "order-42"
        assert body["mode"] == "tests"
        assert body["notes"] == _NOTES


class TestNotesOnTheWireSync:
    def test_create_invoice(self, vendus: VendusClient, items: list[DocumentItem]) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FT"))
            vendus.documents.create_invoice(register_id=1, items=items, notes=_NOTES)
        body = _sent_body(route)
        assert body["type"] == "FT"
        assert body["notes"] == _NOTES

    def test_create_invoice_without_notes(
        self, vendus: VendusClient, items: list[DocumentItem]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FT"))
            vendus.documents.create_invoice(register_id=1, items=items)
        assert "notes" not in _sent_body(route)

    def test_create_invoice_receipt(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FR"))
            vendus.documents.create_invoice_receipt(
                register_id=1, items=items, payments=payments, notes=_NOTES
            )
        body = _sent_body(route)
        assert body["type"] == "FR"
        assert body["notes"] == _NOTES

    def test_create_invoice_receipt_without_notes(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FR"))
            vendus.documents.create_invoice_receipt(register_id=1, items=items, payments=payments)
        assert "notes" not in _sent_body(route)

    def test_create_simplified_invoice(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FS"))
            vendus.documents.create_simplified_invoice(
                register_id=1, items=items, payments=payments, notes=_NOTES
            )
        body = _sent_body(route)
        assert body["type"] == "FS"
        assert body["notes"] == _NOTES

    def test_create_simplified_invoice_without_notes(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FS"))
            vendus.documents.create_simplified_invoice(
                register_id=1, items=items, payments=payments
            )
        assert "notes" not in _sent_body(route)

    def test_blank_notes_are_not_sent(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FR"))
            vendus.documents.create_invoice_receipt(
                register_id=1, items=items, payments=payments, notes="   "
            )
        assert "notes" not in _sent_body(route)


class TestNotesOnTheWireAsync:
    async def test_create_invoice_async(
        self, vendus: VendusClient, items: list[DocumentItem]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FT"))
            await vendus.documents.create_invoice_async(register_id=1, items=items, notes=_NOTES)
        body = _sent_body(route)
        assert body["type"] == "FT"
        assert body["notes"] == _NOTES

    async def test_create_invoice_async_without_notes(
        self, vendus: VendusClient, items: list[DocumentItem]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FT"))
            await vendus.documents.create_invoice_async(register_id=1, items=items)
        assert "notes" not in _sent_body(route)

    async def test_create_invoice_receipt_async(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FR"))
            await vendus.documents.create_invoice_receipt_async(
                register_id=1, items=items, payments=payments, notes=_NOTES
            )
        body = _sent_body(route)
        assert body["type"] == "FR"
        assert body["notes"] == _NOTES

    async def test_create_invoice_receipt_async_without_notes(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FR"))
            await vendus.documents.create_invoice_receipt_async(
                register_id=1, items=items, payments=payments
            )
        assert "notes" not in _sent_body(route)

    async def test_create_simplified_invoice_async(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FS"))
            await vendus.documents.create_simplified_invoice_async(
                register_id=1, items=items, payments=payments, notes=_NOTES
            )
        body = _sent_body(route)
        assert body["type"] == "FS"
        assert body["notes"] == _NOTES

    async def test_create_simplified_invoice_async_without_notes(
        self, vendus: VendusClient, items: list[DocumentItem], payments: list[Payment]
    ) -> None:
        with respx.mock(base_url=_BASE) as router:
            route = router.post("/v1.1/documents").mock(return_value=_ok("FS"))
            await vendus.documents.create_simplified_invoice_async(
                register_id=1, items=items, payments=payments
            )
        assert "notes" not in _sent_body(route)


class TestParseObservations:
    """``observations`` is the stored form of ``notes`` (GET /documents/{id})."""

    _DOC: dict[str, Any] = {  # noqa: RUF012
        "id": 1,
        "type": "FR",
        "number": "FR 2026/1",
        "amount_gross": "10.00",
        "amount_net": "8.13",
    }

    def test_parses_observations(self) -> None:
        doc = _parse_document({**self._DOC, "observations": _NOTES})
        assert doc.observations == _NOTES
        assert doc.raw_response["observations"] == _NOTES

    def test_missing_observations_is_none(self) -> None:
        assert _parse_document(self._DOC).observations is None

    @pytest.mark.parametrize("empty", ["", None])
    def test_empty_observations_is_none(self, empty: str | None) -> None:
        assert _parse_document({**self._DOC, "observations": empty}).observations is None

    def test_get_returns_observations(self, vendus: VendusClient) -> None:
        with respx.mock(base_url=_BASE) as router:
            router.get("/v1.1/documents/1").mock(
                return_value=httpx.Response(200, json={**self._DOC, "observations": _NOTES})
            )
            doc = vendus.documents.get(1)
        assert doc.observations == _NOTES

    async def test_get_async_returns_observations(self, vendus: VendusClient) -> None:
        with respx.mock(base_url=_BASE) as router:
            router.get("/v1.1/documents/1").mock(
                return_value=httpx.Response(200, json={**self._DOC, "observations": _NOTES})
            )
            doc = await vendus.documents.get_async(1)
        assert doc.observations == _NOTES
