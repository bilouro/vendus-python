---
description: "Emite uma fatura Vendus (FT) em Python — linhas, impostos, cliente por NIF e o ATCUD/QR code, com exemplos sync e async."
---

# Fatura (FT)

## O que é

A Fatura (FT) é o documento fiscal padrão em Portugal. Obrigatória para:

- Transações B2B
- B2C onde o cliente fornece NIF
- B2C onde o pagamento é diferido (a crédito); se o cliente paga na hora, usa Fatura-Recibo (FR)

A Vendus comunica automaticamente o documento à AT (hash, ATCUD, QR code).

## Fluxo

```mermaid
sequenceDiagram
    participant App
    participant SDK as vendus SDK
    participant API as Vendus API
    participant AT

    App->>SDK: create_invoice(client, items)
    SDK->>SDK: validar NIF mod 11
    SDK->>API: POST /v1.1/documents (FT)
    API->>AT: comunicar documento
    AT-->>API: hash + ATCUD
    API-->>SDK: Document JSON
    SDK-->>App: Document(id, number, atcud, qrcode...)
```

## Exemplo completo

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
            description="Consultoria",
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

## Parâmetros

| Parâmetro | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `register_id` | `int` | Sim | ID do POS configurado na Vendus |
| `items` | `list[DocumentItem]` | Sim | Pelo menos um item |
| `client` | `ClientData \| None` | Não | Omitir = consumidor final |
| `external_reference` | `str` | Não | Habilita retry seguro do POST |
| `mode` | `DocumentMode \| None` | Não | `TESTS` para um documento de teste não-fiscal |
| `notes` | `str \| None` | Não | Observações do documento, impressas como "Observações" — ver [abaixo](#document-notes) |

## Três formatos de cliente

```python
# Com NIF (B2B)
client.documents.create_invoice(
    register_id=1, items=[...],
    client=ClientData(name="Acme Lda", fiscal_id="123456789"),
)

# Só com nome (cliente não deu NIF)
client.documents.create_invoice(
    register_id=1, items=[...],
    client=ClientData(name="João Silva"),
)

# Consumidor final
client.documents.create_invoice(register_id=1, items=[...])
```

## Variante async

```python
invoice = await client.documents.create_invoice_async(
    register_id=1,
    client=ClientData(name="Acme Lda", fiscal_id="123456789"),
    items=[...],
)
```

## Itens isentos de IVA

Quando `tax_category=TaxCategory.EXEMPT`, a AT exige um código de isenção (M01-M99):

```python
from vendus import DocumentItem, TaxExemption

DocumentItem(
    description="Serviço de educação",
    quantity=Decimal("1"),
    unit_price=Decimal("100.00"),
    tax_category=TaxCategory.EXEMPT,
    tax_exemption=TaxExemption.M07,  # Isento Artigo 9.º do CIVA
)
```

Códigos comuns:

| Código | Significado |
|---|---|
| M01 | Artigo 16.º, n.º 6 do CIVA |
| M07 | Isento Artigo 9.º (saúde, educação) |
| M10 | Regime de IVA de caixa |
| M16 | Isento Artigo 14.º RITI (intracomunitária) |
| M99 | Não sujeito; não tributado |

## Observações do documento { #document-notes }

Usa `notes` para texto livre que pertence ao **documento como um todo** e não a uma das
suas linhas — um número de seguro ou de beneficiário, uma referência de encomenda,
instruções de pagamento:

```python
invoice = client.documents.create_invoice(
    register_id=1,
    client=ClientData(name="Maria Santos", fiscal_id="123456789"),
    items=[...],
    notes="ADSE 123456789\nCódigos de fisioterapia: 5021, 5022",
)
```

A Vendus imprime o texto no documento num bloco próprio de **Observações** — entre a
linha de cabeçalho (data / vencimento / contribuinte / referência) e a tabela de itens — e
guarda-o como `observations` do documento:

```python
client.documents.get(invoice.id).observations  # "ADSE 123456789\nCódigos de fisioterapia: ..."
```

- Disponível em `create_invoice`, `create_invoice_receipt` e `create_simplified_invoice`
  (sync e async). Uma [nota de crédito](credit-note.md) guarda o seu `reason` no mesmo
  campo.
- Enviado como o campo `notes` do pedido à Vendus; lido de volta como `observations`
  (`GET /documents/{id}`). A resposta da criação não traz o campo, por isso
  `invoice.observations` é `None` logo após a criação — lê o documento com `get()` para
  ver o que ficou guardado.
- **As quebras de linha são mantidas.** Cada `\n` (ou `\r\n`) começa uma nova linha no
  documento impresso, e uma linha vazia fica vazia. Caracteres acentuados e símbolos como
  `€ & < > "` são impressos tal como enviados.
- Os espaços no início e no fim são removidos. Um texto vazio ou só com espaços é tratado
  como **sem observações** — nada é enviado e não é levantado nenhum erro.
- **Mantém o texto em poucas linhas.** O SDK não impõe um tamanho máximo e a Vendus não
  documenta nenhum. Em testes ao vivo, 3000 caracteres foram impressos por inteiro num
  documento de uma página; 10 000 caracteres também foram aceites e impressos por
  inteiro, mas as observações passaram da primeira página e o resto do layout do PDF
  ficou desfeito.
- Um documento em **modo de teste** não pode ser lido de volta, por isso as suas
  `observations` não podem ser conferidas com `get()`; no PDF, a Vendus acrescenta às
  observações a sua própria frase "Documento emitido para fins de Formação. Não tem
  validade fiscal.".

## Reverter uma fatura

Uma Fatura (FT) **não pode ser cancelada** — uma vez emitida é um documento fiscal comunicado à AT. O SDK recusa-a antes de qualquer alteração:

```python
client.documents.cancel(invoice.id)
# levanta ValidationError: uma FT não pode ser cancelada — emite uma nota de crédito
```

Para reverter uma FT, emite uma **nota de crédito** que a credita (ver [Nota de Crédito](credit-note.md)):

```python
nc = client.documents.create_credit_note(
    reference_document_id=invoice.id,
    reason="Emitida por erro",
)
```

## Notas

1. **`unit_price` é bruto** (com IVA incluído). O SDK não recalcula.
2. **`external_reference` é a tua âncora de idempotência.** Sem ele, um POST que falhe a meio não pode ser retentado em segurança.
3. **AT é opaca** — `hash`, `atcud` e `qrcode` vêm prontos da Vendus. Nunca precisas falar com a AT diretamente.
4. **`raw_response`** contém o JSON cru se precisares de campos que o SDK ainda não modela.
