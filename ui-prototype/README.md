# The Discretion UI prototype

A separate, independently previewable interface prototype for The Discretion, based on
`design/ui-ux-blueprint.md`. It does not modify the main application, the backend,
or any API contract. By default it runs entirely on **clearly labeled mock data**.

## Preview

The prototype uses the packages already installed at the repository root (`next`,
`react`, `lucide-react`, `zod`, `@playwright/test`), so there is nothing to install
if the main app's `node_modules` exists. (If it does not: `pnpm install` at the root.)

From the repository root:

```sh
node_modules/.bin/next dev ui-prototype --webpack -p 3100
```

or from `ui-prototype/`: `npm run dev`. Open http://localhost:3100.

- `/` — home: what The Discretion does, a drawn preview, how it works, limits, "Get started" and "Try an example"
- `/compare` — add documents (first record, second record, more), compare, examples
- `/analysis` — review workspace (document left, differences right)
- `/about` — background, limits and privacy
- `/review` — earlier address; redirects to `/analysis`

Every page shares one header (Home, Compare documents, Review, About; the current
page is underlined with the highlighter). The review is kept in memory while you
move between pages, and browser Back works between them.

**Prototype controls (for reviewers):** on the Compare documents page, open *Controls for
reviewers* to choose what the next **Compare** shows: a result with differences,
no differences, service cannot read pictures (503), service not responding, a
picture the service cannot open (422), or results The Discretion cannot read.

### Optional: connect the real backend

```sh
# terminal 1 (repository with the backend, Python env with requirements.txt)
RECORDDIFF_CORS_ORIGINS=http://localhost:3100 python -m uvicorn backend.app.main:app --port 8000
# terminal 2
cd ui-prototype && npm run dev:backend
```

No interface code changes are needed; only the data source switches.

## Visual design

A quiet editor workspace: the document is paper on a tinted desk, structure is
drawn with hairlines rather than boxes, and type is Inter (self-hosted by
`next/font`) at a 17px base, with weight used only for hierarchy. One motif
carries the personality: a translucent highlighter yellow. It marks the
relevant words on the page (faint for every difference, stronger for the
selected one, never an outline), repeats on the quoted values in the panel and
sits under the wordmark. Teal is kept for primary actions and focus. Page marks
are positioned in page-relative units, so they stay on the words at every zoom
level and window size. Clicking one opens its difference. When no page picture
is available, the text is drawn as SVG fitted to each recorded box so the marks
still line up.

The home page carries more personality than the workspace: a large tight
headline and one orchestrated moment, in which the highlighter sweeps across the
two different birth dates on two drawn pages and a margin note appears. It is
disabled when reduced motion is requested. The workspace stays plain and dense.

## Structure

```
ui-prototype/
├── app/
│   ├── layout.tsx, page.tsx (home), compare/, analysis/, about/, review/ (redirect)
│   ├── globals.css               Visual system (tokens, components, responsive, print)
│   └── components/               Presentation only — no fetch, no fixtures
│       ├── StartScreen.tsx       Upload, validation, comparing state, examples, prototype controls
│       ├── ReviewWorkspace.tsx   Split workspace, mobile tabs, filter, progress, finish state
│       ├── DocumentViewer.tsx    Page picture or fitted text layout, highlighter marks, redactions, zoom
│       ├── FindingCard.tsx       Short faithful summary first, details on demand, status, note
│       ├── AppHeader.tsx, SiteFooter.tsx, TryExampleButton.tsx
│       ├── ErrorPanel.tsx, ConfirmProvider.tsx, PrintReport.tsx
│       └── SessionProvider.tsx   In-memory session: documents, review, marks, notes
├── lib/
│   ├── data/                     Data access — the only layer that knows where data comes from
│   │   ├── source.ts             Picks mock (default) or backend
│   │   ├── source-types.ts       DataSource interface the UI depends on
│   │   ├── contract.ts           Mirror of backend ReconcileReport + view-model normalization
│   │   ├── mock-source.ts        MOCK: recorded responses + simulated failure modes
│   │   ├── backend-source.ts     Real HTTP calls to the existing endpoints
│   │   ├── offline-example.ts    Fictional example that needs no backend
│   │   └── fixtures/             Unedited responses recorded from the real backend
│   ├── findings.ts               Urgency labels, plain titles, first-sentence summary
│   └── i18n/                     All interface text (English; add ko.ts with the same shape)
├── public/demo/                  Copies of the two fictional example pages
└── tests/                        Browser walkthrough (mock) and live backend check
```

Build output goes to `ui-prototype/node_modules/.prototype-next` so the main app's
`tsc` and `eslint .` (which scan the whole repository) are not affected.

## About the mock data

- `fixtures/case1-orphan-creation.report.json` and `case3-redacted-romanization.report.json`:
  recorded from `GET /api/demo/{case_id}` on the real backend (fictional cases).
- `fixtures/offline-example.report.json`: recorded from `POST /api/reconcile/blocks` for
  the two fictional pages in `public/demo/`.
- In mock mode, **Compare** shows a recorded result with a banner saying it is *not* an
  analysis of the user's files. A failed real comparison never falls back to mock data.

## Checks

```sh
npm run typecheck              # from ui-prototype/
node_modules/.bin/eslint ui-prototype   # from the root
npm run test:browser           # with `npm run dev` running (mock data)
npm run test:live              # with the backend and `npm run dev:backend` running
```

## Needs backend work (not done here)

| Feature | Status |
|---|---|
| Upload → OCR → results (`POST /api/reconcile`) | Interface and adapter ready. On this Mac, PaddleOCR crashes the backend process (segfault, also in the backend's own `python -m backend.app.core.ocr`). |
| Demo pictures `/demo/case{1,2,3}_doc_{a,b}.png` | Referenced by the backend's demo cases but missing from the repository. The UI says so and draws the page from its text. |
| Upload limits and accepted types | Hard-coded from backend defaults (8 files, 15 MB, PNG/JPEG/TIFF/WEBP). A health field exposing them would keep the UI in sync. |
| Multi-page documents / PDF | Not supported by the backend (one picture = one page). |
| Plain-language summaries | The UI shows the first sentence of the backend explanation; a backend `plain_summary` would be better. |
| English label extraction | The regex fallback did not read “Child: …” or “Parents recorded as unknown.” in the fictional English page (offline example shows “name missing”). |
| Cancel on the server | Cancelling stops waiting in the browser; backend OCR keeps running. |
| Review marks and notes | Browser-session only by design (no save endpoint; privacy model). |
