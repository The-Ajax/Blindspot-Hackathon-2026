# 2026 Blindspot Hackathon: The Discretion

(to whom it may concern: this is a rough claude readme we generated because these are instructions for local compilation, not the final publication. we will change it later -- this is tentative.)

(p.s.2: From now on, in an attempt to increase transparancy of our usage of the tool files that are marked with the suffix (AI) before the file extension means that it was majorily written by AI. We have committed towards keeping the content of said AI files human-made, or in other words, we told the AI what to do, and we used AI purely as a tool to help articulate and parse quite reduntant code that would have othewise been overly time consuming.)

## Project layout

| Folder | What it is |
| --- | --- |
| `backend/` | FastAPI service: OCR, entity extraction and record reconciliation (`/api/health`, `/api/demo`, `/api/reconcile`). |
| `ml/`, `data/` | Model training scripts, synthetic training data and demo cases used by the backend. |
| `ui-prototype/` | **The Discretion** web interface (current frontend): landing page, `/compare` upload page and `/analysis` review workspace. |
| `app/`, `lib/` (root) | The original Next.js frontend. |
| `design/` | UI/UX blueprint for the interface. |

## Run the whole project locally

Requires Python 3.10–3.12, Node.js 20.9+ and pnpm.

**Quick start — both together** (after installing the dependencies below):

```sh
pnpm dev:all                                   # or: PYTHON=/path/to/venv/bin/python ./scripts/run-all.sh
```

This starts the backend on port 8000 and The Discretion on http://localhost:3100. Ctrl+C stops both.

Or start them separately:

**1. Backend** (port 8000):

```sh
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -r backend/requirements-ml.txt   # optional: live OCR (PaddleOCR) and local models
RECORDDIFF_CORS_ORIGINS=http://localhost:3000,http://localhost:3100 \
  python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Without trained weights in `models/`, the backend uses its rule-based fallbacks (shown in `/api/health`).

**2. Frontend — The Discretion** (port 3100), connected to the backend:

```sh
pnpm install
NEXT_PUBLIC_RECORDDIFF_DATA=backend NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 \
  node_modules/.bin/next dev ui-prototype --webpack -p 3100
```

Open http://localhost:3100. Leave out `NEXT_PUBLIC_RECORDDIFF_DATA=backend` to run with clearly labeled recorded data and no backend. See `ui-prototype/README.md` for details and tests (`node ui-prototype/tests/prototype.mjs`, `node ui-prototype/tests/backend-live.mjs`).

## Original frontend (repository root)

The first frontend, at the repository root: a source-based Korean/English adoption record comparison interface built with Next.js App Router, TypeScript, Tailwind CSS and Zod.

### Run

Requires Node.js 20.9+ and pnpm.

```sh
pnpm install
cp .env.example .env.local
pnpm dev
```

Open http://localhost:3000. Use **Try an example** without a backend. Both fictional images are explicitly marked as a fictional example. The example flags birth-date and family-background differences and treats 김민수 / Kim Min-soo as the same name.

### Backend configuration

Set `NEXT_PUBLIC_API_BASE_URL` in `.env.local`, then restart the development server (rebuild for production). This public URL must be reachable from the user's browser. The backend must allow CORS for the frontend origin. No API secrets belong in NEXT_PUBLIC variables.

`lib/api.ts` owns types, response validation, multipart requests, category labels and request-order image mapping. It posts repeated `files` and JSON `metadata` to `/api/reconcile`. It never manually sets multipart Content-Type. Failed real requests never fall back to demo data. Retry retains images and metadata.

Backend team must confirm:

- IDs are `doc_1`, `doc_2`, etc. in multipart request order, even if documents in the response are reordered.
- Document dates use valid YYYY-MM-DD strings; each document appears once in the timeline, with its creation/issue date matching `doc_date`.
- The upload interface treats issue dates as optional, but the current backend contract and response validator require a valid issue date for every document. The adapter reports this mismatch explicitly and does not invent dates. Update the backend request/response contract and `lib/api.ts` normalization together before supporting unknown issue dates end to end.
- Discrepancy count equals the returned array length; every source references a returned document.
- Bounding boxes use normalized original-image coordinates and may be null or omitted. Confidence is optional and never treated as document truthfulness.
- OCR blocks and entity values are strings, with the provisional response shape; supported uploads are PNG/JPEG. Backend upload limits, authentication, CORS, retention and request duration remain to be agreed.

The frontend does not display overall backend risk levels or guarantee backend retention practices. Uploaded images, metadata and results are kept in memory; object URLs are revoked on removal, clear and unmount. No localStorage, analytics, or sensitive-content logs are used. Clear session resets all application data. Reloading discards the session.

### Checks

```sh
pnpm typecheck
pnpm lint
pnpm test
pnpm build
```

The **Save report** action opens browser printing; choose Save as PDF to export. Print output includes all differences, document names and issue dates, source references, available extracted text and notes. UI chrome is hidden. Missing coordinates show an explicit fallback while extracted text remains available. Local originals stay attached to response documents via the API adapter.

Browser regression checks use installed Google Chrome. Run `pnpm dev` and `node tests/browser.mjs` in separate terminals. The browser flow uses fictional data and checks validation, adding/removing files, source switching, highlighting, zoom, notes, printing, mobile tabs and start-over confirmation. To verify the configured adapter without a live backend, run the dev server with `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 pnpm dev` and run `node tests/browser-backend.mjs`; the test intercepts requests in the browser. The reduced-motion and landing-page mobile checks are in `node tests/motion.mjs`. No personal records are used. Webpack and Tailwind 3 avoid native compiler restrictions in this macOS execution environment.

### Pages and session lifecycle

`/` introduces The Discretion and lets you add documents. `/analysis` is a simplified, full-height review workspace: the original document stays on the left and one finding at a time appears on the right. A shared client-side provider keeps files and normalized results in memory across Next.js navigation. Browser reloads discard them. Real analysis uses the configured service adapter; missing service configuration never falls back to fictional findings. The example is served separately by `FictionalExampleService` and clearly labeled. Direct visits without results offer document setup. Start over confirms before clearing an active session, revokes previews, clears results and returns to the upload section. No records are written to URLs or browser storage.

`lib/comparison-service.ts` defines the UI's service boundary, the backend adapter, and the isolated fictional example service. `lib/api.ts` remains the request/response contract adapter and category mapping point for the backend team.

Scroll reveals and the horizontal feature-icon ribbon respect reduced-motion preferences. The ribbon can be paused by button, hover, or keyboard focus. Run `node tests/motion.mjs` with the dev server running to verify motion controls and mobile layout.

## AI-use note

Files with `(AI)` in their filenames were AI-generated. While coding this project, we also used ChatGPT and Claude as references.
