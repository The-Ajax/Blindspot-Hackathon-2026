# RecordDiff

RecordDiff is a Blind Spot 2026 prototype for comparing structured information in
Korean and English adoption records. It highlights matched, contradictory, missing,
and uncertain information while retaining the source text supplied for each field.

The current extraction endpoint is deliberately a **mock**: after validating an
uploaded PDF, it returns stable fictional values and does not inspect the document's
contents. This lets the frontend integrate against a working contract while OCR and
field extraction are developed separately.

## Run locally

Python 3.11 or newer is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cp .env.example .env
python3 -m uvicorn backend.app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`, with interactive documentation at
`http://127.0.0.1:8000/docs`.

Run all tests from the repository root:

```bash
python3 -m pytest -q
```

## API

### Health check

```bash
curl http://127.0.0.1:8000/health
```

### Validate a PDF and return fictional extraction data

```bash
curl -X POST http://127.0.0.1:8000/api/documents/extract \
  -F 'language=ko' \
  -F 'file=@fictional-korean-record.pdf;type=application/pdf'
```

Uploads must be readable, unencrypted PDFs. The default limits are 10 MB and 10
pages; `MAX_UPLOAD_BYTES` and `MAX_PDF_PAGES` can override them. Files are processed
in memory and are not persisted.

### Compare reviewed fields

`POST /api/compare` accepts exactly two extracted documents: one with `language`
`ko` and one with `language` `en`. The MVP deterministically supports:

- `birth_date`
- `admission_date`
- `case_number`
- `sex`

The comparison response preserves submitted values, original text, page references,
bounding boxes, and correction flags. A contradiction means only that two recorded
values differ; it does not establish which record is truthful.

Synthetic example payloads are available in `data/synthetic/`.

## Architecture and AI integration

HTTP routes live in `backend/app/routers`, while extraction and comparison logic live
in `backend/app/services`. The replacement OCR/AI pipeline should implement the
existing `extract_document(content, filename, language)` interface so the public API
does not change. Unsupported future fields are retained as uncertain evidence rather
than silently discarded.

## Privacy and limitations

- Use only fictional documents for this public prototype.
- Uploaded files are not stored, but this is a local hackathon demo rather than a
  production system for sensitive records.
- No OCR, identity verification, relative identification, fraud detection, or truth
  determination is currently performed.
- Do not add real adoption records, source quotations, or API keys to this repository.
- Sending records to an external AI service is outside the MVP and would require
  explicit user consent and a separate privacy review.

## AI-use disclosure

OpenAI Codex was used to help plan and implement the initial backend structure,
validation, deterministic comparison logic, documentation, fixtures, and tests.
Team members remain responsible for reviewing the code and accurately representing
the prototype's capabilities. No pre-hackathon application code was reused.
