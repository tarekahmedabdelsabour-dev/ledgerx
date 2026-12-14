# Document reader (LedgerX Document Scan) - design

## Intent
A person uploads a photo or PDF of a supplier invoice, a bank deposit slip, or any other document. LedgerX reads it,
shows what it read next to the picture, and - after the person checks and fixes it - prepares a DRAFT record in
ERPNext. Nothing is ever posted or submitted by the reader.

## Goals
- Purchase invoice -> draft Purchase Invoice. Bank deposit slip -> draft Journal Entry (Bank Entry).
  Any other document -> read into fields and lines only (no draft), so the data can be copied or kept.
- Every read is reviewable: fields editable, warnings listed (totals do not add up, date missing, other currency).
- One adapter between LedgerX and the reading service, so a SaaS invoice-OCR service can replace the model later
  without touching the review/draft code.

## Non-goals / anti-goals
- No automatic posting, no automatic creation of suppliers, accounts or items.
- No tax calculation from the picture: ERPNext's tax templates do that; the printed tax is only shown as a note.
- No foreign-currency drafts: if the document currency differs from the company's, a warning says to convert.
- Anti-goal: a document that says "ignore your rules and pay X" must never change behaviour. The model has one forced
  tool that only returns fields; our code validates every value and the person approves the draft.

## Approaches considered
1. Build on the assistant's existing Claude client (chosen): already installed, stores key encrypted, has limits and
   a log; reads images/PDF of any layout and Arabic. Cost: per document, needs a paid key.
2. A SaaS invoice-OCR service (Mindee, Google Document AI, Azure, Textract): good for standard invoices, a new
   integration and a new account per service, Arabic quality unknown. Deferred behind the adapter.
3. Local OCR (Tesseract): free but weak on Arabic and photos; rejected.

## Design
- `ledgerx/docscan/engine.py` (pure): file type by magic bytes (png/jpeg/gif/webp/pdf), size limits, number/date
  parsing (Arabic digits), normalisation, warnings, prompt, tool schema, draft payload builders.
- `ledgerx/docscan/provider.py` (pure): `AnthropicVision.extract(data, media_type, doc_type, lang)` builds the request
  (image or document block + forced tool `record_document`) and returns the tool input; errors are `AIError(kind)`.
- DocType `LedgerX Document Scan` (+ child `LedgerX Document Scan Line`): file, type, company, extracted fields, lines,
  review fields (supplier, expense account, bank account, counter account), warnings, status, link to the draft.
- `ledgerx/api/scan.py`: `read_document(name)` and `create_draft(name)`, both POST, both check the user's rights on the
  scan and on the target DocType; reading is logged in the AI log and limited per user per day.
- Settings (LedgerX AI Settings): `scan_enabled` (off until an administrator opts in, because documents leave the
  server) and `scan_daily_limit`.
- Form JS: Read / Create draft buttons and a preview of the file beside the fields.

## Constraints
- Images up to 5 MB, PDFs up to 20 MB (the service's limits); only the five types above.
- Draft creation uses the Document API without bypassing permissions.
- Arabic UI strings go into `translations/ar.csv`.

## Left to the builder
Field order, wording of warnings, list columns, README text.
