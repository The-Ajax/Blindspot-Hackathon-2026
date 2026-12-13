# The Discretion — UI/UX Blueprint

Status: proposal for review. No application code has been changed.
Sources: the local working tree (uncommitted Next.js frontend) and `origin/main` (FastAPI backend, 7 commits that are not in the local checkout). I read the backend from a `git archive` export of `origin/main`.

Verification legend used below:
- **Verified (code)**: I read it in the implementation.
- **Verified (run)**: I executed it. *Nothing qualifies in this pass.* The backend's Python dependencies are not installed, and `pnpm` is not on the shell PATH. I did not install anything.
- **Assumption**: inferred and not confirmed.

---

## 1. Repository assessment

### 1.1 What the product is

The Discretion compares two or more scanned adoption records (Korean and English) and flags differences in a small set of facts: child's name, date of birth, birthplace, birth mother/father, origin story ("known family" vs "foundling"), and agency case number. Each flag links to the evidence passage on the scan. Both halves explicitly say the tool **does not decide which record is true** (`backend/app/main.py:50-52`, `schemas.py:188-189`, frontend copy throughout).

Intended users are adult adoptees, their families, and the people helping them. Many are older, may be reading English as a second language, and may be dealing with emotionally heavy material. The brief adds that **older adults** are the priority audience.

### 1.2 The repository is split in two, and the halves do not yet fit together

| | Local working tree (untracked) | `origin/main` (not pulled) |
|---|---|---|
| What | Next.js 16 / React 19 / Tailwind 3 / Zod 4 frontend | FastAPI backend, ML/OCR pipeline, synthetic demo data |
| Paths | `app/`, `lib/`, `public/demo/`, `tests/` at the repo root | `backend/`, `data/synthetic/`, `frontend/__init__.py` (empty placeholder) |
| README | Frontend README (modifies tracked `README.md`) | Backend README |

Integration hazards (verified, git):
- `git pull` will conflict. Both sides change `README.md`. The local untracked `.env.example` and `.gitignore` collide with tracked files of the same names on the remote.
- The backend expects the frontend to live in `frontend/`. Its default demo image root is `frontend/public` (`backend/app/config.py:54-56`), and demo cases reference `/demo/case1_doc_a.png` and similar paths. **Those PNGs exist in neither tree.** The local `public/demo/` only has `korean.svg` and `english.svg`.

### 1.3 Backend: what works

All verified from code.

| Capability | Where | Notes |
|---|---|---|
| `GET /api/health` | `routers/health.py` | Returns `ocr_mode` (`paddleocr`/`unavailable`), `ner_mode`, `discrepancy_mode`, `demo_cases`, `zero_retention`. |
| `GET /api/demo`, `GET /api/demo/{case_id}` | `routers/demo.py`, `services/reconciliation.py:78-130` | Three fictional cases with precomputed OCR blocks: origin-status change + DOB shift, identity conflict, redaction + benign romanization. |
| `POST /api/reconcile/blocks` | `routers/reconciliation.py:35-48` | JSON input of pre-OCR'd documents. Works without OCR libraries. |
| `POST /api/reconcile` (multipart `files[]` and `metadata` JSON, optional `case_title`) | `routers/reconciliation.py:16-32`, `services/reconciliation.py:147-237` | **Returns 503 unless PaddleOCR is installed** (`:162-167`). Accepts PNG/JPEG/TIFF/WEBP (`:36-41`), 2 to 8 files, 15 MB each (`config.py:57-60`). Requires a `Content-Length` header (`privacy.py:21-41`, returns 411/413). |
| Deterministic fallback pipeline | `core/ner_extractor.py` (regex), `core/discrepancy_model.py` (semantic fallback), `core/phonetic_matcher.py`, `core/normalizers.py` | Runs without model weights. XLM-R weights are optional and absent from the repo. |
| Evidence boxes | `ner_extractor.py:47-96` | **Character-level sub-boxes** inside OCR blocks, normalized to 0–1 of the page. Each `SourceRef.bbox` is the entity box (`reconciler.py:590-593`). This is enough to highlight the exact passage. |
| Rich finding text | `reconciler.py:322-570` | Every discrepancy has `title`, `explanation`, `recommended_action`, `follow_up_question`, `severity`, `category`, and `confidence`. |
| Matches as well as differences | `reconciler.py:576-597` | `verified_matches[]` covers romanization variants (e.g. 김민수 / Kim Min-soo) and date-format variants. |
| Redaction detection | `ocr.py:101-135`, `ProcessedDocument.redaction_boxes` | Black-box regions arrive as boxes. |
| Privacy posture | `privacy.py`, `services/reconciliation.py:29-34` | In memory only, `no-store` headers. No authentication exists, which matches the stated design. |
| Tests | `backend/tests/` (56 tests) | Not run in this pass. |

### 1.4 Backend: limits and unfinished parts

- **One image is one single-page document.** There is no PDF support and no page index on boxes. Multi-page records are out of scope until the backend adds pages.
- Live upload needs PaddleOCR on Python 3.10–3.12. Without it, only the demos and `/blocks` work.
- Discrepancy prose is **technical and strongly worded**. Examples: references to the Truth and Reconciliation Commission, "erasure… cannot legitimately disappear", "Treat this as a priority case", "file swap" (`reconciler.py:391-398, 466-475, 565-569`). It also embeds raw severity words ("assigned CRITICAL review priority") in `executive_summary`.
- Findings with no single anchor have `bbox: null` on one or both sides. This covers omitted fields, both-unknown values, and the narrative-level ML finding (`reconciler.py:293-302`).
- `data/synthetic/demo_pair.json` and `comparison_scenarios.json` use an older, unrelated schema and nothing in the code references them (verified, grep).
- Error bodies are FastAPI `{"detail": string | object}`. For bad metadata, `detail` is an object (`routers/reconciliation.py:27-28`).
- The backend sorts findings by severity, then by consecutive document pairs (`reconciler.py:578`), so the order already means something.

### 1.5 Frontend: what works

All verified from code.

- **Routes.** `/` is a long marketing landing page with the upload form embedded at `#upload` (`app/page.tsx:133-152`). `/analysis` is the review workspace (`app/analysis/page.tsx`).
- **Upload.** Drag-and-drop or picker, PNG/JPEG only (`Workspace.tsx:178, 322`). Each document gets a name and an optional issue date, can be removed, and needs at least two documents.
- **Session.** In-memory React context (`SessionProvider.tsx`). Object URLs are revoked on clear. Nothing is persisted, so a reload discards the session.
- **Workspace already has the Overleaf shape**: documents on the left, findings on the right, a resizable divider with keyboard support (`Workspace.tsx:644-666`), and mobile tabs (`:521-543`).
- **Finding detail**: "Difference N of M", the plain-language title (`findingTitle`, `:56-70`), both values with their source records, "Show in document" (switches the left pane and highlights), a generic "Suggested next step" (`:46-54`), "More details" (the raw explanation), a note field, "Mark as reviewed", and Previous/Next.
- **DocumentViewer**: zoom from 70% to 280%, a box overlay with scroll-into-view (`DocumentViewer.tsx:27-33, 77-89`), a plain fallback message when there is no box, and a collapsible "Read extracted text" section.
- **Fictional example**: a frontend-only fixture (`lib/demo.ts`) clearly labeled as made up.
- **Print report**: `window.print()` with a print-only report (`Workspace.tsx:841-907`).
- **Unit tests** for the adapter (`lib/api.test.ts`, 5 tests) and Playwright scripts (`tests/*.mjs`). Not run in this pass.

### 1.6 Frontend: what is broken or unfinished

1. **The API contract does not match the backend.** This is the critical issue. Verified by comparing `lib/api.ts:18-52` with `backend/app/schemas.py:81-197`.

   | Frontend expects | Backend returns |
   |---|---|
   | `report.{timeline[], discrepancy_count, discrepancies[]}` | Flat `ReconcileReport`: `discrepancies[]`, `verified_matches[]`, `timeline.{nodes,edges,state_transitions}`, with no `discrepancy_count` |
   | `documents[].entities`: a record keyed by name | `entities`: an array of `Entity` |
   | `ocr_blocks[].block_id: number`, `bbox` nullable | `ocr_blocks[].id: string`, `bbox` required, plus `block_type` |
   | `doc_id` = `doc_1`, `doc_2`… (used to map local images, `lib/api.ts:111`) | `doc_<uuid hex>` (`services/reconciliation.py:211`). **The response order is upload order** (`reconciler.py:656`), so mapping by array index works. |
   | `doc_date` required and valid (`lib/api.ts:113, 142-145`) | `doc_date` **optional** (`schemas.py:60, 85`) |
   | Category codes `DOB_ALTERATION`, `IDENTITY_MISMATCH`, `POTENTIAL_ORPHAN_CREATION`… (`lib/api.ts:75-87`) | `CONSISTENT`, `CLERICAL_ERROR`, `MATERIAL_CONTRADICTION`, `REDACTED_OR_MISSING`, plus a fine-grained `pattern` |

   **Result:** every real `/api/reconcile` response fails `responseSchema.parse`. The user sees "The backend returned an invalid response" (`lib/api.ts:171-173`). The frontend README's note that the backend requires dates is wrong for this backend.
2. The frontend discards `title`, `recommended_action`, `follow_up_question`, `verified_matches`, `redaction_boxes`, `severity`, and the `pattern` value. It replaces the backend's specific guidance with generic `nextStep()` text.
3. Errors show only `HTTP <status>` and ignore the backend's `detail` (`lib/api.ts:165-166`). A 503 for "OCR not installed" therefore looks like a generic failure.
4. Review status and notes live in `Workspace` component state (`Workspace.tsx:118-119`). The "Add documents" link in the workspace top bar goes to `/`, which unmounts the workspace, so **notes and review marks are silently lost**.
5. The upload accepts PNG/JPEG. The backend also accepts TIFF/WEBP, and archival scans are often TIFF.
6. The frontend sends no `doc_type`, although the backend accepts one per document (`DocumentMeta.doc_type`).
7. Readability falls short for older adults (verified in CSS). The base font is 14px (`globals.css:19`). The stylesheet has more than 100 declarations at 9–13px. Muted text `#718078` on the paper color measures 3.97:1, which fails WCAG AA for body text. Labels use tracked all-caps eyebrows ("ORIGINAL DOCUMENT", "STEP 3 · RECORD REVIEW"). `globals.css` is 2,781 lines from several layered redesigns (two token sets, `--navy…` and `--rd-*`), so dead CSS is likely.
8. The landing page has animated ribbons and scroll reveals (`LandingMotion.tsx`) that respect reduced motion, but they push the actual task below the fold.

### 1.7 Constraints that shape the interface

- One page per document. The left pane is an image viewer, not a paginated PDF viewer.
- Analysis is synchronous and all-or-nothing. There is no job ID, progress, or streaming, so the loading UI cannot show real progress.
- There are no accounts and no server storage. Review state lives in the browser session, which is a deliberate privacy property, so the UI must warn before data is lost.
- Live analysis may be unavailable when OCR is not installed. `/api/health` reports this before upload, so the UI can say so up front.
- A finding always involves exactly two documents (`source_a`, `source_b`), even in 3+ document cases.

---

## 2. Primary user journey

```
Start ─▶ Add documents ─▶ Check & compare ─▶ (Comparing…) ─▶ Review differences ─▶ Finish & save
  │            │                                                  │                     │
  └ Try example┘                                                  └ optional: matches,  └ Print / Save PDF,
                                                                     all text, timeline    Start over
```

1. **Start.** A one-screen home states what the tool does in one sentence and offers two buttons: **Add your documents** and **Try a made-up example**. If `/api/health` reports `ocr_mode: "unavailable"`, a calm notice appears before the user does any work: "Comparing your own scans is not available on this computer yet. You can still try the example."
2. **Add documents.** The user adds two or more scans, one row per document. Each row has a thumbnail, a name (pre-filled from the file name), and an optional issue date. Optional extra fields per document ("What kind of record is this?") sit behind a "More about this document" disclosure.
3. **Compare.** One primary button, **Compare these documents**, shows what will happen: "Your scans will be sent to the comparison service on this computer. Nothing is saved." Validation errors appear inline next to the affected row.
4. **Comparing.** A full-screen calm state with text-only steps ("Reading the text on each page…" and "Comparing names, dates and places…") and a **Cancel and go back** button. The steps are not a real progress bar (see §1.7).
5. **Review.** The workspace opens on difference 1, with its passage highlighted in the left pane. For each difference the user:
   1. reads the plain summary,
   2. compares the two quoted values,
   3. presses **Show in First record** or **Show in Other record** to see each passage,
   4. optionally reads why this matters, what to do next, and a question to ask the agency,
   5. optionally writes a note,
   6. presses **Mark as looked at and go to next**.
6. **Finish.** When all differences are marked, the panel shows "You have looked at all 4 differences", with **Save or print a report** and **Start a new comparison**. Leaving or reloading with unsaved notes triggers a confirmation.

---

## 3. Screen-by-screen blueprint

### Screen A — Home / Start (`/`)

- **Purpose**: orient the user and start the task. **Primary action**: Add your documents.
- **Hierarchy**:
  1. A heading in plain words, e.g. "Compare your adoption records side by side".
  2. One sentence: "See where names, dates and places differ, and where each one appears on the page."
  3. A primary button and a secondary button.
  4. Three short points: what it checks, what it does not decide, and privacy.
- **Components**: `PageHeader`, `PrimaryButton`, `SecondaryButton`, `ServiceStatusNotice` (driven by health), `PlainNote`.
- **Behavior**: the existing marketing sections ("How it works", evidence, privacy) move below the fold or to an **About** page. Autoplay ribbon motion is removed from the task path.
- **Desktop**: a single centered column, max 680px wide. **Mobile**: the same column with full-width buttons stacked and the primary button first.
- **Preserve**: the existing privacy and limitation copy, and the "difference ≠ which is correct" message.

### Screen B — Add documents (`/` with an upload step, or `/compare`; see decision D4)

- **Purpose**: collect scans and minimal metadata. **Primary action**: Compare these documents (enabled with 2 or more documents).
- **Layout**: a step indicator (1 Add documents · 2 Review differences, written as text, not icons) → a large drop area that is also a button (minimum 120px tall, "Choose scans from your computer") → the document list → a sticky footer containing the action button and a status line ("2 documents added. You can compare now.").
- **Document row**: an 88px thumbnail, **Document name** (required), **Date on the document (if known)** (optional, native date input), **Remove** (text plus icon, with confirmation via undo toast), and **More about this document** (optional), which reveals a "Kind of record" select mapped to `doc_type`.
- **Limits shown up front**: "PNG, JPEG, TIFF or WEBP pictures. One page per picture. Up to 8 pictures, 15 MB each." The values should come from configuration; see the integration gaps.
- **Errors**: inline per row (wrong type, too large) and summarized at the top with focus moved to the first error.
- **Mobile**: rows stack vertically, the thumbnail sits above the fields, and the camera/file picker opens through the same button.
- **Preserve**: the existing `add()` validation, object-URL lifecycle, labels, and 48px controls.

### Screen C — Comparing (transient)

- **Purpose**: reassure during a request that can take several seconds or longer. **Primary action**: Cancel and go back. This keeps the files.
- **Layout**: centered. The heading reads "Comparing your documents…", followed by three steps that update on a timer only if labeled as general steps, or a static list otherwise. No percentage is shown. A spinner appears only when reduced motion is off.
- **Behavior**: the existing `AbortController` cancel stays. Focus moves to the heading, which is announced through `aria-live`.

### Screen D — Review workspace (`/analysis`)

Detailed in §4.

```
┌───────────────────────────────────────────────────────────────────────────────┐
│ The Discretion   Comparing: Intake card · Adoption certificate   [Save report] [Start over] │
├──────────────────────────────────────────┬────────────────────────────────────┤
│ [ First record ▾ Intake card (1978-03-14)]│ Differences to look at   2 of 5 looked at │
│ [ Make smaller ][ 100% ][ Make larger ][Fit]│ ┌ Show: All ▾ ┐                          │
│ ┌──────────────────────────────────────┐ │ ─────────────────────────────────────── │
│ │                                      │ │ Difference 1 of 5 · Needs a look        │
│ │   scan image                         │ │ The birth date is different            │
│ │      ┏━━━━━━━━━━━━━━━━━┓  ← highlight │ │                                        │
│ │      ┃ 생년월일 1978.3.12┃              │ │ ┌ First record ─────┐┌ Other record ──┐│
│ │      ┗━━━━━━━━━━━━━━━━━┛              │ │ │ “1978년 3월 12일” ││ “June 2, 1977” ││
│ │                                      │ │ │ [Show on page]    ││ [Show on page] ││
│ └──────────────────────────────────────┘ │ └───────────────────┘└────────────────┘│
│ ▸ Read the text from this page           │ What this means (plain summary)        │
│                                          │ ▸ Why this may matter                  │
│                                          │ ▸ What you could do next               │
│                                          │ ▸ A question you could ask the agency [Copy] │
│                                          │ Your note (optional) [            ]     │
│                                          │ [← Previous]  [Mark as looked at, next →]│
├──────────────────────────────────────────┴────────────────────────────────────┤
│ ▸ Things that match (3)   ▸ Document order and dates                          │
└───────────────────────────────────────────────────────────────────────────────┘
```

### Screen E — Finish / report

This is the completion state of the right panel, not a separate page, plus the existing print layout.

- **Primary action**: Save or print a report. **Secondary**: Start a new comparison (with confirmation), Go back to a difference.
- The print layout adds the backend's `recommended_action`, `follow_up_question`, the matches list, and the user's notes. Today it prints the generic `nextStep()` text instead.

### Screen F — Direct visit to `/analysis` with no session

This already exists (`Workspace.tsx:937-955`). Keep it with clearer copy: "There is nothing to review yet. Add documents to start." Include a single button.

---

## 4. Document review workspace

### 4.1 Existing capabilities (keep)

| Capability | Status |
|---|---|
| Left/right split, resizable, keyboard-operable divider | Exists (`Workspace.tsx:644-666`) |
| One document shown at a time; switch with "First record / Other record" buttons plus a select | Exists (`:566-605`) |
| Selecting a finding shows source A and highlights its box; "Show in document" switches to source B | Exists (`:601-610, 757-762`) |
| Box overlay with scroll into view; fallback text when there is no box | Exists (`DocumentViewer.tsx:27-33, 77-96`) |
| Zoom with labeled buttons | Exists |
| Extracted OCR text in a disclosure | Exists |
| Previous/Next, "N of M", reviewed checkbox, per-finding note | Exists (local state; see §1.6 item 4) |
| Mobile two-tab layout with "Back to difference" | Exists |
| Print report | Exists |

### 4.2 Proposed changes and additions

| # | Feature | Backend support | Notes |
|---|---|---|---|
| W1 | **Adapt to `ReconcileReport`** so real results load | Exists | Frontend-only rewrite of `lib/api.ts`. This must come first. |
| W2 | **Plain summary line per finding** generated from `field` + `pattern` (e.g. `DOB_SHIFT` → "The birth date is different by about 3 months") | Data exists | A frontend copy table keyed on `pattern`. The backend `title` is the fallback. |
| W3 | **Layered explanation**: summary always visible; "Why this may matter" (backend `explanation`), "What you could do next" (`recommended_action`), and "A question you could ask" (`follow_up_question`, with a Copy button) are collapsible | Exists | Replaces the generic `nextStep()`. Strongly worded text is never the first thing a user reads. |
| W4 | **"Show on page" per value.** Clicking it switches the left pane to that document, centers the box, and briefly pulses the outline (static outline under reduced motion). The left-pane header always says which record and which difference is highlighted. | `bbox` exists, may be null | When `bbox` is null, the pane shows "We could not find the exact spot on this page. The text it was read from is shown below." It opens the extracted text with the matching block marked, found by `entity_id` → `Entity.block_id` → `OCRBlock.id`. Exists for one-sided omissions; not available for narrative findings. |
| W5 | **Passage preview in the right panel**: a small cropped image of each source box, shown next to its quoted value, so the user can compare both passages without switching | `bbox` + local image exist | Pure frontend: a CSS crop of the local object URL. This is the most useful single addition for older users because it avoids back-and-forth switching. |
| W6 | **Redaction overlay**: hatched boxes over `redaction_boxes`, labeled "Blacked out on the original" | Exists | Optional toggle, on by default. |
| W7 | **Show: filter** (one select, not chips): All · Needs a look · Looked at · Bigger differences first | `severity` exists | Advanced filters (by field, by document pair) go in "More filters". The default view is the backend's order. |
| W8 | **Review status**: three states, *Needs a look* / *Looked at* / *Come back later*, as a segmented control with text. A progress line at the top reads "2 of 5 looked at". | Client only | Moved into `SessionProvider` so status survives navigation. No backend persistence, by design. |
| W9 | **"Things that match"** (collapsed): shows `verified_matches`, e.g. "김민수 and Kim Min-soo are the same name written two ways" | Exists | Reassuring, and it cuts down on false alarms. |
| W10 | **Document order and dates** (collapsed): a simple ordered list from `timeline.nodes`, with dates and the changed facts between neighbors (`edges[].mutations`) | Exists | A text list, not a graph diagram. |
| W11 | **Review priority**: whether and how to show `severity` | Exists | **Open decision D2.** Proposed: no colors or words like "Critical". Two neutral groups, "Look at these first" (CRITICAL/HIGH) and "Other differences". |
| W12 | **Unsaved-work guard**: `beforeunload` plus confirmation on Start over / Add documents when notes or status exist | Client only | Required because state is memory-only. |
| W13 | Multi-page documents, page thumbnails | **Missing** | Needs backend page support. Out of scope for v1. |

### 4.3 Interaction rules

- Selecting a difference: the left pane switches to `source_a`'s document, highlights it, and scrolls it into view. Focus stays in the right panel, and an `aria-live` region announces "Showing difference 2 of 5 in First record: Intake card".
- The left-pane document switcher always lists all documents. The two involved in the current difference are marked "in this difference".
- Keyboard: `J`/`K` or `[`/`]` for next/previous are optional power-user shortcuts and never the only way. Every action has a visible button.
- Zoom persists per document. "Fit page" resets it. Browser zoom up to 200% must keep the layout usable; the panes stack below roughly 1000px of effective width.
- **Mobile (<720px)**: the existing tabs are renamed **Difference** and **Page**. "Show on page" switches to the Page tab. A sticky "Back to difference 2" bar sits at the bottom. The passage preview (W5) means many users never need the Page tab.

---

## 5. Interface states

| State | Where | Content and recovery |
|---|---|---|
| Initial | Home | Two buttons. A service notice appears if health says OCR is unavailable or the backend is unreachable. |
| Service not configured (`NEXT_PUBLIC_API_BASE_URL` unset) | Home / Add | "Comparing your own scans isn't set up here yet. Try the made-up example." The **Compare** button stays visible with that explanation and is not silently disabled. |
| Empty upload | Add | Drop area plus "Add at least two pictures to compare." |
| One file | Add | "Add one more document to compare." |
| Invalid file | Add | Inline on the rejected file: "This file is a PDF. Please add a picture (PNG, JPEG, TIFF or WEBP) of each page." |
| Loading | Comparing | Steps plus Cancel. Files are kept on cancel. |
| Network failure (`TypeError`) | Add | "We couldn't reach the comparison service. Your documents are still here." Buttons: **Try again**, **Try the example**. |
| 503 OCR unavailable | Add | Shows the backend `detail` translated into plain words, plus Try the example. |
| 413 / 415 / 422 / 411 | Add | Mapped to the specific file when the message names it (the backend includes `upload.filename`). The row is marked. |
| Invalid response (contract drift) | Add | "The results couldn't be read. Your documents are still here." The technical detail goes in a "Details for the helper" disclosure. |
| Success, differences found | Workspace | Opens on difference 1. |
| Success, zero differences | Workspace | "No differences were found in the details we check (names, dates, places, family information, case numbers)." Things that match opens by default, and a reminder says the documents may still be worth reading in full. |
| Partial result | Workspace | Per finding: no box → text fallback (W4). Low OCR confidence → "Some words on this page may have been read wrongly; compare with the picture." Fallback model mode (`model_status`) → one small line in "About this result". |
| All reviewed | Workspace | Finish panel (Screen E). |
| No session at `/analysis` | Workspace | Screen F. |
| Reload / leave | Browser | `beforeunload` confirmation when notes or status exist. After a reload: "Your earlier review was cleared when the page reloaded. Nothing was stored." |

Error copy rules: say what happened, state that the user's documents are safe, give one clear next action, never apologize at length, and never show a bare HTTP code as the main message.

---

## 6. Backend integration map

"Exists" means present in `origin/main` code (verified by reading). "Missing" items are **not implemented**.

| UI action | Endpoint | Request | Response fields used | Gaps / missing support |
|---|---|---|---|---|
| Check service on load | `GET /api/health` | — | `ocr_mode`, `ner_mode`, `discrepancy_mode`, `demo_cases`, `zero_retention` | Exists. Upload limits (`max_files`, `max_file_bytes`) and accepted types are **not exposed**, so the frontend must hard-code them. *Suggested addition, not implemented:* include limits in health. |
| Try example | `GET /api/demo` → `GET /api/demo/{case_id}` | `case_id`; `live_ocr=false` | `DemoCaseSummary.{case_id,title,subtitle,document_count}`; full `ReconcileReport`; `documents[].image_url` | Exists, but **the demo PNGs referenced by `image_url` don't exist**. Either generate them into `frontend/public/demo/` or keep the local SVG fixture. The `scenario` and `expected_risk_level` copy is technical and should not be shown as-is. |
| Compare uploaded scans | `POST /api/reconcile` (multipart) | `files` (repeated), `metadata` = JSON `[{title, doc_type?, doc_date?}]` (one entry per file, in the same order), `case_title?` | Whole `ReconcileReport` | Exists. The frontend currently sends `title, doc_date` only and **requires dates**; it should send `doc_date` only when present (`null`/omitted is valid) and add `doc_type`. A 503 without PaddleOCR is expected in dev. |
| Map results to local images | — | — | `documents[i]` ↔ `uploads[i]` (upload order, `reconciler.py:656`) | Works by index. `doc_id` is a UUID, so the frontend's `doc_N` assumption must go. *Suggested:* the backend echoes an `upload_index` for robustness (not implemented). |
| Show difference list | — | — | `discrepancies[].{id, field, fact_key, category, severity, pattern, title}` | Exists. |
| Show values and passages | — | — | `source_a/b.{doc_id, doc_title, value, bbox, entity_id}`; `documents[].{page_width,page_height}` | Exists. `bbox` may be null. |
| Text fallback for a passage | — | — | `entities[].{id, block_id}` → `ocr_blocks[].{id, text, bbox, confidence, block_type}` | Exists. |
| Explanations and next steps | — | — | `explanation`, `recommended_action`, `follow_up_question` | Exists. Plain-language rewriting is a frontend copy layer. *Optional backend improvement:* a `plain_summary` field (not implemented). |
| Show redactions | — | — | `documents[].redaction_boxes[]` | Exists. |
| Things that match | — | — | `verified_matches[]` | Exists. |
| Document order | — | — | `timeline.nodes[].{doc_id,title,doc_date,order}`, `timeline.edges[].mutations[]` | Exists. |
| Overall summary | — | — | `executive_summary`, `overall_risk_level`, `risk_score` | Exists, but **recommend not showing** these in the main view (decision D2). |
| Read extracted text | — | — | `documents[].full_text` / `ocr_blocks` | Exists. |
| Error messages | any | — | `detail` (string, or `{message, errors}` for 422 metadata) | Exists. The frontend must parse `detail`. |
| Review status, notes | — | — | — | **Missing by design.** Client-only. There is no save endpoint, and adding one would conflict with the privacy model. |
| Save report | — | — | — | Client print only. There is no server PDF. |
| Multi-page / PDF documents | — | — | — | **Missing**: needs a backend page model and `page` on boxes. |
| Cancel analysis on the server | — | — | — | **Missing**: the client abort only stops waiting, and server-side OCR continues. |

---

## 7. Visual system

The direction is a **quiet reading room**. The scan is the most important object on screen, so the interface around it stays calm, neutral, and high-contrast. The memorable element is the **evidence highlight**: one confident orange outline that ties a sentence on the right to a spot on the page. Everything else stays quiet. I deliberately move away from the current cream-plus-Georgia look, which reads as a generic template and has low-contrast muted text.

### 7.1 Typography

| Role | Face | Why |
|---|---|---|
| UI and body (Latin) | **Atkinson Hyperlegible Next** (variable, open license) | Designed for low-vision readers. Distinct letterforms (I/l/1, 0/O) help when reading names and case numbers. |
| Korean text | **Pretendard** (open license), fallback `"Apple SD Gothic Neo", "Noto Sans KR"` | Clear Hangul with metrics that pair well with the Latin face. Apply it with `lang="ko"`, which the code already does for OCR text. |
| Quoted record values | Same families at a heavier weight, inside a bordered "quote" box | The values are the data, so they should not get a monospace face. |

Self-host the fonts to respect the no-third-party posture. Use `font-display: swap`.

Scale (rem, root 16px; **body is 1.125rem = 18px minimum**):

| Token | Size / line-height | Use |
|---|---|---|
| `text-sm` | 16px / 1.5 | Secondary info only. This is the floor; nothing goes smaller. |
| `text-base` | 18px / 1.6 | Body, form fields, buttons |
| `text-lg` | 20px / 1.5 | Quoted values, panel headings |
| `text-xl` | 24px / 1.35 | Difference title |
| `text-2xl` | 30px / 1.25 | Page headings |
| `text-3xl` | 38px / 1.2 | Home heading only |

Rules:
- Sentence case everywhere and no all-caps eyebrows. The existing "STEP 3 · RECORD REVIEW"-style labels should be removed.
- Measure is at most 70 characters in the right panel.
- `font-variant-numeric: tabular-nums` for dates.
- Format dates with `Intl.DateTimeFormat` and write the month as a word ("12 March 1978"), never "3/12/1978". The month/day ambiguity is itself a finding type.

### 7.2 Color

All ratios computed (WCAG 2.x). Bg = `#F5F6F3`, card = `#FFFFFF`.

| Token | Hex | Contrast | Use |
|---|---|---|---|
| `ink` | `#17212B` | 15.0 on bg | Text |
| `ink-secondary` | `#46525C` | 7.4 on bg | Secondary text. Replaces `#718078`, which measures 3.97 and fails. |
| `surface` / `card` | `#F5F6F3` / `#FFFFFF` | — | App background / panels |
| `page-well` | `#DDE1DD` | — | Neutral grey surround behind scans, so the white paper edge stays visible |
| `primary` | `#1D5C55` (deep teal, continues the current brand teal) | 7.1 on bg; white on it 7.7 | Primary buttons, selected state |
| `link` / `focus` | `#1D4F91` | 7.5 on bg | Links, 3px focus ring with 2px offset |
| `evidence` | `#C2410C` outline 3px + fill `rgba(255, 200, 0, .28)` | Outline 5.2 on white | The highlight on scans and the matching left border on the active finding |
| `status-needs` | `#8A4B00` | 6.3 | "Needs a look", always with text and an icon |
| `status-done` | `#1E6B3A` | 6.0 | "Looked at" |
| `error` | `#A12A1F` | 6.8 | Errors, always with text and an icon |

Rules:
- Color is never the only signal.
- Do not use red for severity, so differences don't read as accusations.
- Provide a `prefers-contrast: more` variant that removes the fill tints.
- `color-scheme: light` only in v1. A dark scan surround would distort how the documents look.

### 7.3 Spacing, shape, and targets

- 8px spacing grid. Panel padding is 24px on desktop and 16px on mobile.
- **Minimum target size is 48×48px.** Primary buttons are 56px tall, and targets are at least 8px apart.
- Corner radius by hierarchy: 4px on inputs, quote boxes, and the evidence outline; 8px on buttons; 12px on panels. Not one radius everywhere.
- One 1px border color (`#C9CFCB`). No drop shadows except a single subtle one on the sticky footer.
- **Buttons always carry text.** Icons are optional and `aria-hidden`. Labels state the outcome: "Compare these documents", "Show on page", "Mark as looked at and go to next", "Save or print a report", "Start a new comparison".
- Disclosure sections use native `<details>`/`<summary>` with a large chevron and the whole row clickable. This is how advanced controls stay out of the way.

### 7.4 Accessibility rules

These apply the web-design-guidelines to this audience.

- WCAG 2.2 AA minimum, AAA contrast for body text where the tokens above allow it.
- Keep `user-scalable`, and the layout must reflow at 200% zoom and 320px width.
- Add a skip link to "Differences".
- Use a hierarchical heading structure: one `h1` per view. The workspace currently has two `h1`s, at `Workspace.tsx:558` and `:675`.
- `aria-live="polite"` for selection changes and the review count. `role="alert"` for errors only.
- Focus moves to the new difference heading on Next/Previous. Focus is never hidden under sticky bars (`scroll-margin`).
- Respect `prefers-reduced-motion`. The highlight pulse becomes a static outline.
- Long names or values wrap (`overflow-wrap: anywhere`) and are never truncated, because truncating a name hides evidence.
- No hover-only information, and no time limits.
- Destructive actions (Remove document, Start over) offer undo or a clear confirmation that names what will be lost.
- Use the copy voice of plain verbs in second person: "you", "your documents". Avoid technical words such as "OCR", "NER", "entity", "bbox", "confidence", and "risk score". If they're needed at all, they go in a "Details for helpers" disclosure.

---

## 8. Implementation outline

### 8.1 Reusable components

All are React components, because the project uses React 19 / Next 16.

| Component | Built from | Notes |
|---|---|---|
| `ServiceStatus` (hook + notice) | New | Reads `/api/health` once. |
| `DocumentDropzone`, `DocumentRow` | Extract from `Workspace.tsx` | Add TIFF/WEBP, limits, and per-row errors. |
| `StepHeader` | Existing `simple-steps` | Text steps. |
| `ReviewLayout` (split + mobile tabs) | Extract from `Workspace.tsx` | Keep the divider logic. |
| `DocumentViewer` | Existing | Add a list of boxes (evidence + redactions), labels, the active-document header, and block fallback. |
| `EvidenceCrop` | New | CSS crop of the local image by bbox. |
| `FindingCard` | Extract | Summary, values, disclosures. |
| `ValueQuote` | New | Quoted value, record name, date, and "Show on page". |
| `ReviewStatusControl`, `ReviewProgress` | Replace the checkbox | State lives in the session. |
| `Disclosure` | Native `details` styled | Used everywhere advanced. |
| `CopyButton` | New | For the follow-up question. |
| `ErrorPanel` | Existing `simple-error` | Maps backend `detail`. |
| `PrintReport` | Existing | Add backend guidance, matches, and notes. |

Data-layer note: keep `lib/comparison-service.ts` as the boundary. Rewrite `lib/api.ts` so `responseSchema` mirrors `ReconcileReport` and `normalize()` maps documents to uploads by index and outputs a UI model (`ReviewModel`) that components consume. Components then never touch raw backend fields. Move `reviewed`/`notes` into `SessionProvider`, keyed by discrepancy `id` rather than array index.

### 8.2 First version (essential)

1. Repo consolidation (decision D1): move the frontend into `frontend/`, merge the READMEs and `.env.example` files, and keep the backend in place.
2. Contract adapter rewrite + tests against a recorded `/api/demo/case1_orphan_creation` response.
3. Backend demo as the example path. Demo images must be produced first; otherwise keep the local SVG fixture.
4. Error mapping (`detail`, 503) plus the health-driven notice.
5. Workspace: W2–W4, W8, W12, then the visual-system tokens applied to the existing screens.
6. Upload: TIFF/WEBP, optional dates actually optional, limits shown.
7. Print report update.

### 8.3 Later

W5 passage crops (high value; first in line if time allows), W6 redaction overlay, W7 filter, W9 matches, W10 document order, `doc_type` field, keyboard shortcuts, Korean UI language toggle, backend `plain_summary` and limits in health, multi-page support (backend first).

### 8.4 Build order

1. Consolidate repo → 2. tokens and type scale in a fresh, small stylesheet. Retire unused CSS gradually; don't rewrite everything at once. → 3. API adapter + session state move → 4. Workspace finding card + viewer fallback → 5. Upload screen → 6. States and errors → 7. Home simplification → 8. Print → 9. Later items.

Each step should be checked with the existing `pnpm typecheck/lint/test` and the Playwright scripts, updated for the new contract. Per `AGENTS.md`, read the bundled Next.js 16 docs in `node_modules/next/dist/docs/` before writing code.

---

## 9. Open decisions

| # | Decision | Recommendation |
|---|---|---|
| D1 | How to combine the local frontend with `origin/main` | Move the frontend into `frontend/`, which the backend already expects, then pull and resolve the README/.env/.gitignore conflicts. |
| D2 | Show backend severity / overall risk to users? | No labels like "Critical", and no risk score. Use two neutral groups, "Look at these first" and "Other differences". |
| D3 | How much of the backend's strong historical wording (TRC, "erasure", "priority case") users see | Plain summary first; backend text only inside "Why this may matter". Get a reviewer with adoptee-community experience to approve the plain-summary table. |
| D4 | Keep the marketing landing page on `/` or make `/` the task start | Make `/` the task start and move the marketing content to `/about`. |
| D5 | Example source: backend demo cases (need PNGs) or the current frontend SVG fixture | Backend demos once images exist, since they exercise the real contract; the SVG fixture is the offline fallback. |
| D6 | UI language: English only, or an English/Korean toggle in v1? | English v1 with Korean-ready strings; the toggle comes later. |
| D7 | Should the backend expose upload limits and a `plain_summary`? | Yes. These are small additive backend changes, listed as missing and not implemented. |
