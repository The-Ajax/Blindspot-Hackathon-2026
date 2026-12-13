# RecordDiff Backend Guide

This guide explains the backend as a system. Read it with the code open and follow each linked
module from the outside inward.

## 1. The central mental model

A web request crosses four boundaries:

```text
client → FastAPI router → application service → domain pipeline → Pydantic response
```

- A **router** understands HTTP: forms, files, status codes, and JSON bodies.
- A **service** coordinates a use case, such as reading uploads and invoking OCR.
- The **domain pipeline** understands documents, language, evidence, and comparisons.
- A **schema** is the contract shared with the frontend.

Keeping those roles separate matters. You can unit-test date parsing without starting a server,
replace PaddleOCR without changing endpoint shapes, and change CORS without touching comparison
rules.

## 2. Startup and dependency flow

`backend/app/main.py` exposes both `create_app()` and the ASGI object `app`.

1. `.env` is loaded.
2. `Settings` captures configuration once.
3. `build_runtime()` creates the NER adapter, discrepancy adapter, reconciler, and demo dictionary.
4. Multipart limits and middleware are installed.
5. Routers are included.
6. Uvicorn imports `backend.app.main:app` and serves it using ASGI.

The application factory is important for tests: a test can inject temporary settings or fake
engines instead of modifying global variables.

`backend/app/config.py` also sets model libraries to offline mode before optional ML imports occur.
Configuration includes paths, CORS origins, file count, and byte limits. `Settings` is frozen so a
request cannot accidentally change global configuration.

`backend/app/runtime.py` owns expensive, long-lived objects. Engines should be created once per
process, not once per request. FastAPI dependencies retrieve them from `app.state`.

## 3. Endpoint behavior

### `GET /api/health`

This reports capability, not just liveness. It tells the frontend whether OCR is installed,
whether NER/classification use custom weights or fallbacks, which device is active, and how many
demo cases loaded.

### `GET /api/demo`

This returns small summaries from `data/synthetic/advanced_demo_cases.json`. These are fictional,
precomputed cases safe for a public demonstration.

### `GET /api/demo/{case_id}`

By default, it passes checked-in OCR blocks into the reconciler. With `live_ocr=true`, it instead
loads a configured demo image and runs local OCR. Demo paths are resolved under one allowed root;
path traversal outside that root is rejected.

### `POST /api/reconcile/blocks`

This is the most useful development endpoint. It accepts structured OCR blocks and exercises
extraction, normalization, name matching, timeline construction, and reconciliation without
requiring PaddleOCR. It is ideal for the frontend, tests, and integration with another OCR system.

### `POST /api/reconcile`

This accepts 2–8 image scans plus JSON metadata in a multipart form.

1. Middleware rejects missing, invalid, or oversized `Content-Length` before multipart parsing.
2. The service checks count and metadata alignment.
3. Each file's MIME type and byte length are validated.
4. Pillow decodes the bytes to confirm they are a real supported image.
5. OCR runs in Starlette's thread pool so CPU work does not block the async event loop.
6. OCR text is language-detected and converted into a `PrecomputedDocument`.
7. The reconciler runs in the thread pool.
8. Every `UploadFile` is closed in `finally`, including error paths.

The upload service reads in bounded chunks. Checking size only after `await upload.read()` would
allow an arbitrarily large file to occupy memory before rejection.

## 4. Pydantic schemas

`backend/app/schemas.py` is the public vocabulary.

- `BBox` uses normalized `{x, y, w, h}` values from 0 to 1. Normalized coordinates work on any
  rendered page size.
- `OCRBlock` is one OCR line or one detected redaction region.
- `Entity` is a meaningful field extracted from blocks and linked back by `block_id` and `bbox`.
- `PrecomputedDocument` is endpoint input; `ProcessedDocument` adds entities and full text.
- `SourceRef` makes every comparison traceable to a document and optional bounding box.
- `Discrepancy` contains classification, explanation, action, sources, and detector.
- `TimelineNode` stores facts at one document stage; `TimelineEdge` stores changes between stages.
- `ModelStatus` tells consumers exactly which engine modes generated the response.
- `PrivacyAttestation` describes application behavior, including its limitations.
- `ReconcileReport` is the complete frontend response.

All models inherit `StrictModel`, whose `extra="forbid"` rejects misspelled or unexpected keys.
This converts silent contract drift into an immediate validation error.

## 5. The domain layers

### Layer 1: OCR (`core/ocr.py`)

`load_image()` decodes bytes with Pillow, applies EXIF orientation, and enforces a pixel limit.
`OCREngine` lazily imports PaddleOCR because lightweight demo mode should work without it.
`poly_to_bbox()` converts OCR polygon pixels into normalized geometry.
`detect_redaction_regions()` finds solid dark components using OpenCV when available or a NumPy
fallback. `sort_reading_order()` creates stable top-to-bottom, left-to-right ordering.

### Layer 2: extraction (`core/ner_extractor.py`)

The extractor has two paths:

- Custom path: XLM-R token classification produces BIO entity spans.
- Fallback path: bilingual labels and spatial neighbors extract conservative key/value pairs.

Both paths return the same `Entity` schema. Model candidates pass plausibility guards, and labelled
form fields take precedence over questionable model output. Character offsets estimate sub-boxes
inside a larger OCR line so the UI can highlight the value rather than the whole row.

### Shared normalization (`core/normalizers.py`)

Normalization converts presentation variants into comparable meaning while retaining raw evidence.

- Bilingual field labels map to canonical fields such as `DOB` and `AGENCY_ID`.
- Value status distinguishes present, redacted, unknown, and empty.
- Date parsing handles Korean, ISO, written English, numeric, Dangi-calendar, and common OCR digit
  confusions.
- Location normalization maps Korean, modern Romanization, and historical spellings such as Pusan
  to canonical cities and provinces.
- Origin classification maps narrative evidence to broad states without deciding which is true.

### Layer 3: phonetic names (`core/phonetic_matcher.py`)

Korean names cannot be compared safely with plain string equality. The matcher:

1. Decomposes Hangul syllables into jamo.
2. Produces Revised Romanization candidates.
3. Collapses common historical phonetic variations.
4. Tries Eastern, Western, and registry name order.
5. Uses surname aliases, RapidFuzz, and optional Double Metaphone.
6. Returns the score components and explanation rather than only a boolean.

A fuzzy result is evidence of similarity, never proof that two people are identical.

### Layer 4A: pair classifier (`core/discrepancy_model.py`)

If custom XLM-R weights exist, `_PairModel` returns four-class probabilities. Otherwise,
`semantic_fallback()` applies transparent rules for dates, names, locations, origin descriptions,
and identifiers. Pseudo-probabilities keep the API shape stable but are heuristics—not calibrated
empirical probabilities. `ModelStatus` makes this distinction visible.

The neutral categories are:

- `CONSISTENT`
- `CLERICAL_ERROR`
- `MATERIAL_CONTRADICTION`
- `REDACTED_OR_MISSING`

### Layer 4B: reconciliation (`core/reconciler.py`)

The reconciler extracts entities, orders documents by date, and creates a directed acyclic graph.
Consecutive documents use `PROVENANCE` edges; nonconsecutive pairs use `CROSS_CHECK` edges. Each
field-specific comparator produces a finding with two source references.

The final priority score is a deterministic sum of severity points. Despite legacy field names
`risk_score` and `overall_risk_level`, these values mean **review priority only**. They are not
probabilities or legal findings. The executive summary explicitly says so.

## 6. Privacy claims—what they do and do not mean

The application does not intentionally persist upload content and sets `Cache-Control: no-store`.
Multipart thresholds are raised above the accepted request cap, and upload references are closed
and dropped.

This is not secure erasure. Python, native libraries, the operating system, proxies, crash dumps,
or infrastructure could retain memory or traffic. Production use would require a threat model,
deployment controls, encryption, retention verification, dependency review, and explicit consent.

## 7. How to debug one result

Trace a surprising finding in this order:

1. Inspect `documents[].ocr_blocks`: did OCR read the text correctly?
2. Inspect `documents[].entities`: did extraction choose the right field and box?
3. Compare `value` with `normalized_value`: did normalization change meaning?
4. Inspect `detector` and `model_status`: was this a rule or a custom model?
5. Read `source_a` and `source_b`: are the correct documents paired?
6. Reproduce the smallest case through `/api/reconcile/blocks`.
7. Add a regression test before changing the rule.

That process prevents fixing a downstream symptom when the real problem occurred earlier.
