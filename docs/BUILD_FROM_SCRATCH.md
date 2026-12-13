# Build RecordDiff From Scratch: Learning Path

The goal is not to retype the finished repository. Build one working vertical slice at a time,
predict what each test should do, and only then compare your version with the reference code.

## Working method

For every stage:

1. Write the smallest implementation yourself.
2. Explain each function aloud in one sentence.
3. Write a failing test before adding the next behavior.
4. Use `/docs` or a tiny JSON example to observe the boundary.
5. Commit the stage while it works.

Use a separate practice directory or branch so the reference remains available.

## Stage 0: Python foundations

Be comfortable with functions, classes, dataclasses, type hints, dictionaries, lists, exceptions,
context managers, imports, virtual environments, and `async`/`await` basics. Learn that a type hint
documents intent but Pydantic performs runtime validation.

Exercise: write a typed function that accepts two strings and returns a `Literal` status. Test it
with `pytest.mark.parametrize`.

## Stage 1: create a FastAPI/Uvicorn skeleton

Create:

```text
practice/
├── backend/
│   ├── __init__.py
│   └── app/
│       ├── __init__.py
│       └── main.py
└── requirements.txt
```

Implement only `GET /api/health`. Run:

```bash
python3 -m uvicorn backend.app.main:app --reload
```

Understand these terms before continuing:

- ASGI is the interface between Uvicorn and FastAPI.
- Uvicorn owns sockets and the event loop.
- FastAPI maps HTTP requests to Python callables.
- `backend.app.main:app` means “import this module, then find this object.”

Test the endpoint with `TestClient`.

## Stage 2: design the data contract

Implement `BBox`, `OCRBlock`, and `PrecomputedDocument` with Pydantic. Use `extra="forbid"` and
field bounds. Add a `/api/reconcile/blocks` endpoint that initially returns the validated input.

Tests to write:

- A bounding box below 0 or above 1 fails.
- An unknown JSON property fails.
- Fewer than two documents fails.
- OpenAPI shows the correct request shape.

Lesson: the schema is not storage. It is a validated message crossing a boundary.

## Stage 3: write deterministic normalization

Implement one function at a time:

1. `value_status()` for present, unknown, redacted, and empty.
2. `parse_date()` for ISO dates.
3. Add Korean year/month/day.
4. Add English month names.
5. Add invalid-date handling and only then OCR-tolerant substitutions.

Do not begin with every format. Each new format needs positive and negative tests. A parser should
return `None` when uncertain rather than guessing.

Then add one small city alias table (`부산`, `Busan`, `Pusan`) and expand it only from real needs.

## Stage 4: extract labelled fields

Start without ML. Given OCR blocks such as `생년월일: 1978년 3월 12일`, implement:

- Canonical bilingual label lookup.
- `Key: value` parsing.
- A right-neighbor lookup for forms where label and value occupy separate blocks.
- A source entity containing `block_id`, raw value, confidence, and bounding box.

Tests should cover ambiguous one-character Korean labels and ensure words such as `부산` are not
misread as the label `부`.

Lesson: extraction finds evidence; normalization interprets formatting. Do not combine them.

## Stage 5: compare one field end to end

Implement DOB comparison only:

- both missing → no finding;
- one missing → missing/redacted finding;
- both valid and equal → consistent;
- small difference → potential clerical difference;
- large difference → material contradiction requiring review;
- unparsable value → uncertain.

Return `source_a` and `source_b`. Verify that original strings and bounding boxes survive the whole
pipeline. At this point you have a genuine vertical slice.

## Stage 6: understand Korean name matching

Implement in increasing sophistication:

1. Unicode normalization and punctuation cleanup.
2. Hangul syllable decomposition using the U+AC00 formula.
3. Basic Revised Romanization tables.
4. Historical surname aliases such as 김/Kim/Gim and 이/Lee/Yi/Rhee.
5. Eastern and Western name-order candidates.
6. RapidFuzz score components.
7. Optional Double Metaphone.

Always return an explanation and component scores. Test known variants and clearly different names.
Never translate a fuzzy score into identity proof.

## Stage 7: build the timeline

Represent each processed document as a node. Sort by `doc_date`, using upload order only as a stable
fallback. Connect consecutive nodes with provenance edges and other pairs with cross-check edges.
Assert that the graph is acyclic.

Compare every relevant pair, not only adjacent documents, because a later translation may differ
from both an original intake form and an intermediate report.

## Stage 8: assemble the report

Add findings, verified matches, model status, privacy information, and an executive summary.
Calculate a transparent review-priority score from named severity weights.

Test that:

- Reversing upload order does not change chronological order.
- Every finding has two sources.
- Benign Romanization is a verified match.
- Unknown is not treated as a contradiction.
- Summary counts match the actual arrays.
- Wording never claims which document is truthful.

## Stage 9: add image decoding and OCR

First use Pillow only:

- Read bytes through `io.BytesIO`.
- Apply EXIF orientation.
- Convert to RGB.
- Set a maximum pixel count.
- Reject invalid images.

Next adapt PaddleOCR behind an `OCREngine` class. Import it lazily so tests and demo mode do not
require the large dependency. Convert polygon coordinates into normalized boxes and sort reading
order. Run OCR in a thread pool because it is CPU-bound and synchronous.

Keep `/api/reconcile/blocks`; it lets every later layer be tested even when OCR is unavailable.

## Stage 10: secure the upload boundary

Add multipart handling only after the core works.

- Require bounded `Content-Length` before parsing.
- Set the multipart spool threshold above the accepted request cap.
- Restrict MIME types and verify content by decoding.
- Read each file in limited chunks.
- Close every upload in `finally`, including failures.
- Do not log filenames together with extracted content.
- Add `Cache-Control: no-store`.

Understand the limitation: “the application does not persist uploads” is defensible; “bytes are
securely erased” is not.

## Stage 11: add optional model adapters

Only now introduce custom NER and pair-classification weights. Each adapter should:

- Load lazily and once.
- Expose `custom_weights`, `fallback`, or `unavailable` mode.
- Produce the same schema in every mode.
- Validate model spans before accepting them.
- Prefer explicit labelled evidence over dubious predictions.
- Fall back safely if dependencies or weights are absent.

Do not call fallback pseudo-probabilities “calibrated.” Benchmark custom models separately with
held-out fictional pairs and report real metrics only.

## Stage 12: refactor into the final modules

Once the behavior is covered by tests, separate:

- configuration;
- long-lived runtime objects;
- middleware;
- HTTP routers;
- orchestration services;
- pure domain logic;
- Pydantic contracts.

Refactoring before tests risks changing behavior invisibly. Refactoring after tests lets the suite
act as a safety net.

## Mastery checklist

You understand the backend when you can answer these without looking:

1. Why does Uvicorn need `backend.app.main:app`?
2. Why are OCR calls placed in a thread pool?
3. Why keep raw and normalized values together?
4. Why are normalized boxes between 0 and 1?
5. What is the difference between missing, unknown, redacted, and unreadable?
6. Why can Romanization similarity never prove identity?
7. How does fallback mode differ from custom-weight mode?
8. Where can an oversized request consume memory?
9. Why is a review-priority score not a probability?
10. How would you reproduce one incorrect finding with the smallest possible test?

Build these stages yourself, and use the reference implementation only to review your choices.
