# RecordDiff

RecordDiff is a FastAPI/Uvicorn prototype for evidence-linked comparison of Korean and English
adoption records. It combines deterministic normalization, Korean-name phonetic comparison,
optional local OCR and local model adapters, and a provenance-oriented reconciliation report.

RecordDiff identifies differences that deserve human review. It does **not** determine which
document is true, prove fraud, identify relatives, or establish legal responsibility.

## Quick start: lightweight mode

The lightweight installation runs synthetic demos and accepts precomputed OCR blocks. It does not
install PaddleOCR, PyTorch, or model weights.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
cp .env.example .env
python3 -m uvicorn backend.app.main:app --reload
```

Open:

- Swagger UI: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/api/health`
- Demo list: `http://127.0.0.1:8000/api/demo`

Run tests:

```bash
python3 -m pytest -q
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Reports API, OCR, extraction, classifier, privacy, and demo status. |
| `GET` | `/api/demo` | Lists checked-in fictional demo cases. |
| `GET` | `/api/demo/{case_id}` | Reconciles a fictional case using precomputed OCR blocks. |
| `POST` | `/api/reconcile/blocks` | Reconciles JSON documents whose OCR blocks were produced elsewhere. |
| `POST` | `/api/reconcile` | Validates, OCRs, and reconciles 2–8 image scans; requires optional OCR dependencies. |

`POST /api/reconcile` accepts multipart form data:

- `files`: repeated PNG, JPEG, TIFF, or WEBP files.
- `metadata`: a JSON list with one `{title, doc_type, doc_date}` object per file.
- `case_title`: optional display title.

The default limit is eight 15 MB images. Accepted multipart bodies stay below the configured
in-memory spool threshold, and the application does not intentionally persist uploads.

## Optional live OCR and local models

The pinned PaddleOCR stack supports Python 3.10–3.12. Use one of those versions for the full
installation:

```bash
python3 -m pip install -r requirements.txt
python3 -m pip install -r backend/requirements-ml.txt
```

Place optional model weights under:

```text
models/
├── xlmr_adoption_ner/
└── xlmr_discrepancy_clf/
```

Without weights, the NER and discrepancy components use deterministic fallbacks. The health
endpoint reports which mode is active; the API never silently presents fallback output as custom
model output.

## Architecture

```text
backend/app/
├── main.py                 # application factory and middleware/router wiring
├── config.py               # immutable environment-backed settings
├── runtime.py              # long-lived engines and demo loading
├── privacy.py              # bounded multipart and no-cache response policy
├── schemas.py              # strict Pydantic API contract
├── routers/                # HTTP-only request/response handling
├── services/               # orchestration across the domain layers
└── core/
    ├── ocr.py              # image decoding, OCR, redaction-region detection
    ├── normalizers.py      # bilingual keys, dates, places, statuses
    ├── phonetic_matcher.py # Hangul/Latin name comparison
    ├── ner_extractor.py    # model adapter plus deterministic extraction fallback
    ├── discrepancy_model.py# model adapter plus deterministic pair fallback
    └── reconciler.py       # timeline, field comparisons, findings, report assembly
```

See [Backend Guide](docs/BACKEND_GUIDE.md) for a code walkthrough and
[Build From Scratch](docs/BUILD_FROM_SCRATCH.md) for the learning sequence.

## Privacy and interpretation

- Uploaded bytes are processed locally and are not intentionally written to disk or a database.
- Dropping Python references is not secure memory erasure; the API states this honestly.
- Optional model libraries are configured for offline operation, and application code makes no
  third-party AI API calls.
- Review-priority levels and scores are deterministic triage heuristics, not validated
  probabilities and not findings of wrongdoing.
- Only fictional records belong in this public repository.

## AI-use disclosure

OpenAI Codex assisted with planning, implementation, review, refactoring, documentation, and
tests. The team remains responsible for understanding the code, validating behavior, documenting
limitations, and accurately representing results.
