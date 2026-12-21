---
description: "Issue a Vendus invoice (Fatura, FT) from Python — line items, taxes, client by NIF and the ATCUD/QR code, with sync and async examples."
---

# Invoice (FT)

## What it is

The Invoice (FT) is the standard Portuguese fiscal document. Required for:

- B2B transactions
- B2C where the client provides a NIF
- B2C where payment is deferred (on credit); if the client pays on the spot, use Invoice-Receipt (FR)

Vendus automatically reports the document to AT (hash, ATCUD, QR code).

## Flow

```mermaid
sequenceDiagram
    participant App
    participant SDK as vendus SDK
    participant API as Vendus API
    participant AT

    App->>SDK: create_invoice(client, items)
    SDK->>SDK: validate NIF mod 11
    SDK->>API: POST /v1.1/documents (FT)
    API->>AT: report document
    AT-->>API: hash + ATCUD
    API-->>SDK: Document JSON
    SDK-->>App: Document(id, number, atcud, qrcode...)
```

## Full example

```python
from decimal import Decimal
from vendus import ClientData, DocumentItem, TaxCategory, VendusClient

client = VendusClient.from_env()

invoice = client.documents.create_invoice(
    register_id=1,
    client=ClientData(
        name="Acme Lda",
        fiscal_id="123456789",
        email="billing@acme.pt",
        address="Rua das Flores 123",
        postalcode="1000-001",
        city="Lisboa",
        country="PT",
    ),
    items=[
        DocumentItem(
            description="Consulting",
            quantity=Decimal("10"),
            unit_price=Decimal("75.00"),
            tax_category=TaxCategory.NORMAL,
        ),
    ],
    external_reference="ORD-2026-001",
)

print(invoice.id)             # 12345
print(invoice.number)         # "FT 2026/123"
print(invoice.gross_amount)   # Decimal("922.50")
print(invoice.atcud)          # "AAAAAAAA-123"
print(invoice.qrcode)         # "A:123456789*B:..."
```

## Parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `register_id` | `int` | Yes | POS register ID configured in Vendus |
| `items` | `list[DocumentItem]` | Yes | At least one item |
| `client` | `ClientData \| None` | No | Omit = final consumer |
| `external_reference` | `str` | No | Enables safe POST retries |
| `mode` | `DocumentMode \| None` | No | `TESTS` for a non-fiscal test document |
| `notes` | `str \| None` | No | Document-level notes, printed as "Observações" — see [below](#document-notes) |

## Three client shapes

```python
# With NIF (B2B)
client.documents.create_invoice(
    register_id=1, items=[...],
    client=ClientData(name="Acme Lda", fiscal_id="123456789"),
)

# Name only (client did not provide NIF)
client.documents.create_invoice(
    register_id=1, items=[...],
    client=ClientData(name="João Silva"),
)

# Final consumer
client.documents.create_invoice(register_id=1, items=[...])
```

## Async variant

```python
invoice = await client.documents.create_invoice_async(
    register_id=1,
    client=ClientData(name="Acme Lda", fiscal_id="123456789"),
    items=[...],
)
```

## VAT-exempt items

When `tax_category=TaxCategory.EXEMPT`, AT requires an exemption code (M01-M99):

```python
from vendus import DocumentItem, TaxExemption

DocumentItem(
    description="Education service",
    quantity=Decimal("1"),
    unit_price=Decimal("100.00"),
    tax_category=TaxCategory.EXEMPT,
    tax_exemption=TaxExemption.M07,  # Exempt Article 9.º CIVA
)
```

Common codes:

| Code | Meaning |
|---|---|
| M01 | Article 16.º, n.º 6 CIVA |
| M07 | Exempt Article 9.º (health, education) |
| M10 | Cash VAT regime |
| M16 | Exempt Article 14.º RITI (intra-community) |
| M99 | Not subject; not taxed |

## Document notes (Observações) { #document-notes }

Use `notes` for free text that belongs to the **document as a whole** rather than to one
of its lines — an insurance or membership number, a purchase-order reference, payment
instructions:

```python
invoice = client.documents.create_invoice(
    register_id=1,
    client=ClientData(name="Maria Santos", fiscal_id="123456789"),
    items=[...],
    notes="ADSE 123456789\nPhysiotherapy codes: 5021, 5022",
)
```

Vendus prints the text on the document in an **Observações** block of its own — between
the header row (date / due date / tax id / reference) and the items table — and stores it
as the document's `observations`:

```python
client.documents.get(invoice.id).observations  # "ADSE 123456789\nPhysiotherapy codes: ..."
```

- Available on `create_invoice`, `create_invoice_receipt` and `create_simplified_invoice`
  (sync and async). A [credit note](credit-note.md) stores its `reason` in the same field.
- Sent as the Vendus request field `notes`; read back as `observations`
  (`GET /documents/{id}`). The create response does not carry it, so
  `invoice.observations` is `None` right after creation — read the document back with
  `get()` to see what was stored.
- **Line breaks are kept.** Each `\n` (or `\r\n`) starts a new line on the printed
  document, and an empty line stays empty. Accented characters and symbols such as
  `€ & < > "` print as sent.
- Leading and trailing whitespace is trimmed. Text that is empty or only whitespace is
  treated as **no notes** — nothing is sent, and no error is raised.
- **Keep it to a few lines.** The SDK enforces no maximum length and Vendus documents
  none. In live tests 3,000 characters printed in full on a one-page document; 10,000
  characters were accepted and printed in full as well, but the notes ran past the first
  page and the rest of the PDF layout broke.
- A **test-mode** document cannot be read back, so its `observations` cannot be checked
  with `get()`; on its PDF Vendus appends its own "Documento emitido para fins de
  Formação. Não tem validade fiscal." sentence to the notes.

## Reversing an invoice

A Fatura (FT) **cannot be cancelled** — once issued it is a fiscal document reported to the AT. The SDK refuses it before any change:

```python
client.documents.cancel(invoice.id)
# raises ValidationError: a FT cannot be cancelled — issue a credit note instead
```

To reverse an FT, issue a **credit note** that credits it (see [Credit Note](credit-note.md)):

```python
nc = client.documents.create_credit_note(
    reference_document_id=invoice.id,
    reason="Issued in error",
)
```

## Notes

1. **`unit_price` is gross** (includes VAT). The SDK does not recompute.
2. **`external_reference` is your idempotency anchor.** Without it, a POST that fails mid-flight cannot be safely retried.
3. **AT is opaque** — `hash`, `atcud`, and `qrcode` come ready from Vendus. You never need to talk to AT directly.
4. **`raw_response`** holds the raw JSON if you need fields the SDK doesn't model yet.
