"""Document models: invoices, credit notes, line items, status/type enums."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from vendus.models.tax import TaxCategory, TaxExemption


class DocumentType(str, Enum):
    """Vendus document type codes.

    ``UNKNOWN`` is a forward-compatibility sentinel: the live API can return type
    codes this enum does not model (e.g. ``RG``, seen on real accounts but absent
    from the documents/types reference). Parsing maps any unmodelled code to
    ``UNKNOWN`` instead of failing — the exact code is always preserved in
    ``Document.raw_response["type"]``.
    """

    INVOICE = "FT"  # Fatura
    SIMPLIFIED_INVOICE = "FS"  # Fatura Simplificada
    INVOICE_RECEIPT = "FR"  # Fatura-Recibo
    GLOBAL_INVOICE = "FG"  # Fatura Global
    CREDIT_NOTE = "NC"  # Nota de Crédito
    DEBIT_NOTE = "ND"  # Nota de Débito
    OWN_ASSETS_GUIDE = "GA"  # Guia de Ativos Próprios
    RETURN_GUIDE = "GD"  # Guia de Devolução
    SHIPPING_GUIDE = "GR"  # Guia de Remessa
    DELIVERY_NOTE = "GT"  # Guia de Transporte
    TABLE_BILL = "DC"  # Consulta de Mesa
    PROFORMA = "PF"  # Fatura Pró-Forma
    QUOTE = "OT"  # Orçamento
    ORDER = "EC"  # Encomenda
    RECEIPT = "RG"  # Recibo — observed live; absent from the documents/types reference
    UNKNOWN = "UNKNOWN"  # forward-compat sentinel; raw code stays in raw_response


class DocumentMode(str, Enum):
    """Working mode for a document (Vendus ``mode`` field).

    NORMAL issues a real fiscal document that Vendus communicates to the AT.
    TESTS issues a non-fiscal "Modo de Formação/Testes" document that is **not**
    communicated to the AT (no fiscal validity) — the safe way to test.

    When omitted on a create call, Vendus uses the register's configured mode.
    """

    NORMAL = "normal"
    TESTS = "tests"


class DocumentStatus(str, Enum):
    """Normalized status. Mapped from Vendus raw strings by normalize_status()."""

    DRAFT = "draft"
    ISSUED = "issued"
    CANCELLED = "cancelled"
    PAID = "paid"
    PARTIALLY_PAID = "partially_paid"


# Vendus raw status -> SDK enum
_STATUS_MAP: dict[str, DocumentStatus] = {
    "N": DocumentStatus.ISSUED,
    "A": DocumentStatus.CANCELLED,
    "draft": DocumentStatus.DRAFT,
    "paid": DocumentStatus.PAID,
    "partial": DocumentStatus.PARTIALLY_PAID,
}


def normalize_status(raw: str | None) -> DocumentStatus:
    """Map a Vendus raw status to the SDK enum. Unknown values default to ISSUED."""
    if raw is None:
        return DocumentStatus.ISSUED
    return _STATUS_MAP.get(raw, DocumentStatus.ISSUED)


class DocumentItem(BaseModel):
    """A line item on a document."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    description: str = Field(..., description="Description shown on the document line.")
    quantity: Decimal = Field(..., gt=0)
    unit_price: Decimal = Field(..., ge=0, description="Gross unit price including tax.")
    tax_category: TaxCategory = Field(
        ...,
        description="VAT category. Maps to Vendus tax_id (e.g. NORMAL -> 'NOR').",
    )
    tax_exemption: Optional[TaxExemption] = Field(
        default=None,
        description="Required by AT when tax_category is EXEMPT. Use an M01-M99 code.",
    )
    discount: Optional[Decimal] = Field(default=None, ge=0, le=100)
    product_id: Optional[int] = None
    reference: Optional[str] = None


class CreditLine(BaseModel):
    """Selects one line of an original document to credit on a partial credit note.

    ``row`` is the 1-based position of the line on the original document. ``qty``
    is how much of it to credit; ``None`` credits the line's full remaining
    quantity. Pass a list of these to ``create_credit_note(lines=...)`` for a
    partial credit; omit it to credit the whole document.
    """

    model_config = ConfigDict(extra="forbid")

    row: int = Field(..., ge=1, description="1-based row of the original document line.")
    qty: Optional[Decimal] = Field(
        default=None, gt=0, description="Quantity to credit; None = the line's full creditable qty."
    )


class Document(BaseModel):
    """A document returned by Vendus after creation or lookup."""

    model_config = ConfigDict(extra="ignore", arbitrary_types_allowed=True)

    id: int
    type: DocumentType
    subtype: Optional[str] = None
    number: str
    date: Optional[datetime] = None
    local_time: Optional[datetime] = None
    system_time: Optional[datetime] = None
    gross_amount: Decimal
    net_amount: Decimal
    tax_amount: Optional[Decimal] = None
    hash: Optional[str] = None
    atcud: Optional[str] = None
    tax_authority_id: Optional[str] = Field(
        default=None,
        description=(
            "AT-generated document id. Only set once Vendus has communicated the "
            "document to the AT; empty for test-mode (non-fiscal) documents."
        ),
    )
    observations: Optional[str] = Field(
        default=None,
        description=(
            "Document-level notes, printed on the document as 'Observações'. Set with "
            "the `notes` argument of the create methods (a credit note stores its "
            "`reason` here). Vendus returns it when a document is read back with "
            "`get()`; None when the document has none or the response omits it."
        ),
    )
    qrcode: Optional[str] = Field(default=None, description="AT QR code payload.")
    output: Optional[str] = None
    output_data: Optional[str] = None
    status: DocumentStatus = DocumentStatus.ISSUED

    # Escape hatch (R9) — unparsed JSON from Vendus.
    raw_response: dict[str, Any] = Field(default_factory=dict)
