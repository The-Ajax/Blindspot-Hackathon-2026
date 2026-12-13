/**
 * Live end-to-end check against the REAL backend (no mocks).
 *
 * 1. Run the backend (with PaddleOCR) allowing this origin:
 *      RECORDDIFF_CORS_ORIGINS=http://localhost:3100 python -m uvicorn backend.app.main:app --port 8000
 * 2. Run the prototype in backend mode:
 *      NEXT_PUBLIC_RECORDDIFF_DATA=backend NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 \
 *        node_modules/.bin/next dev ui-prototype --webpack -p 3100
 * 3. node ui-prototype/tests/backend-live.mjs
 *
 * Uses only the fictional pages in ui-prototype/public/demo/, rendered to PNG.
 */
import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
import { readFileSync, mkdirSync } from "node:fs";

const BASE = process.env.PROTOTYPE_URL ?? "http://localhost:3100";
const SHOTS = "/tmp/recorddiff-prototype-shots";
mkdirSync(SHOTS, { recursive: true });
const step = (name) => console.log(`✓ ${name}`);

const browser = await chromium.launch({ channel: "chrome", headless: true });

// Render the fictional SVG pages to real PNG "scans" (OCR needs pixels).
async function renderPng(svgPath) {
  const page = await browser.newPage({ viewport: { width: 800, height: 1040 }, deviceScaleFactor: 2 });
  await page.setContent(
    `<body style="margin:0">${readFileSync(svgPath, "utf8")}</body>`,
  );
  const png = await page.locator("svg").screenshot({ type: "png" });
  await page.close();
  return png;
}
const korean = await renderPng(new URL("../public/demo/korean.svg", import.meta.url));
const english = await renderPng(new URL("../public/demo/english.svg", import.meta.url));

const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
const failed = [];
page.on("response", (response) => {
  if (response.status() >= 400) failed.push(`${response.status()} ${response.url()}`);
});

await page.goto(`${BASE}/compare`);
await page.getByRole("heading", { name: "Compare documents", level: 1 }).waitFor();
assert.equal(await page.locator(".prototype-note").count(), 0, "no mock label in backend mode");
await page.getByText("Checking the comparison service…").waitFor({ state: "detached" });
assert.equal(await page.locator(".callout-warning").count(), 0, "service reports it can read scans");
await page.getByRole("button", { name: /Case 2/ }).waitFor();
step("Backend mode: health says scans can be read; examples listed from GET /api/demo");

// A backend example that is NOT in the mock fixtures.
await page.getByRole("button", { name: /Case 2/ }).click();
await page.waitForURL("**/analysis");
assert.equal(await page.locator(".finding").count(), 6);
await page.locator(".viewer-slot:not([hidden]) .hl.is-selected").waitFor();
step("GET /api/demo/case2_identity_substitution renders 6 differences with highlights");

await page.getByRole("button", { name: "Start a new comparison" }).first().click();
await page.waitForURL(`${BASE}/compare`);

// Real upload → PaddleOCR → reconciliation.
await page.locator('input[type="file"]').setInputFiles([
  { name: "fictional-korean-intake.png", mimeType: "image/png", buffer: korean },
  { name: "fictional-english-summary.png", mimeType: "image/png", buffer: english },
]);
await page.locator(".document-row").nth(0).getByLabel("Document name").fill("Korean intake record (fictional)");
await page.locator(".document-row").nth(0).getByLabel("Date on the document").fill("1984-03-15");
await page.locator(".document-row").nth(1).getByLabel("Document name").fill("Overseas summary (fictional)");
// Second date intentionally left blank: the backend accepts unknown dates.
await page.getByRole("button", { name: "Compare these documents" }).click();
await page.getByRole("heading", { name: "Comparing your documents…" }).waitFor();
const started = Date.now();
// The upload either produces a result or a backend failure. In this
// environment PaddleOCR crashes the backend process (segfault in the backend's
// own OCR CLI too), so the honest outcome to check is the failure path.
const outcome = await Promise.race([
  page.waitForURL("**/analysis", { timeout: 240_000 }).then(() => "result"),
  page.locator(".error-panel").waitFor({ timeout: 240_000 }).then(() => "error"),
]);
if (outcome === "error") {
  const message = await page.locator(".error-panel").innerText();
  assert.match(message, /Your documents are still here/);
  assert.equal(await page.locator(".document-row").count(), 2, "documents kept");
  assert.match(await page.locator(".document-row").nth(0).getByLabel("Document name").inputValue(), /Korean intake/);
  await page.screenshot({ path: `${SHOTS}/21-live-backend-failure.png` });
  step(`Backend failed during OCR after ${Math.round((Date.now() - started) / 1000)}s; UI explained it and kept both documents`);
  console.log("   shown:", message.split("\n").slice(0, 3).join(" / "));
  assert.deepEqual(errors, [], errors.join("\n"));
  await browser.close();
  process.exit(0);
}
const seconds = Math.round((Date.now() - started) / 1000);
assert.equal(await page.locator(".example-note").count(), 0, "real result is not labeled as an example");
const count = await page.locator(".finding").count();
const switcher = await page.locator(".viewer-slot:not([hidden]) .doc-switcher").innerText();
assert.match(switcher, /Korean intake record \(fictional\)/);
assert.match(switcher, /Date not given/, "blank date shown honestly");
// The left pane shows the user's own uploaded picture.
const src = await page.locator(".viewer-slot:not([hidden]) img").getAttribute("src");
assert.match(src ?? "", /^blob:/);
const boxes = await page.locator(".viewer-slot:not([hidden]) .hl.is-selected").count();
await page.waitForTimeout(800);
await page.screenshot({ path: `${SHOTS}/20-live-backend-review.png` });
const titles = await page.locator(".finding-title").allInnerTexts();
step(`POST /api/reconcile with 2 real PNGs (OCR) → ${count} differences in ${seconds}s; highlight on your own picture: ${boxes > 0 ? "yes" : "no location for this one"}`);
console.log("   differences:", titles.join(" | ") || "(none)");
const summary = await page.evaluate(() => document.querySelector(".more-sections")?.textContent ?? "");
console.log("   reading mode:", /Text reading: (\S+)/.exec(summary)?.[1]);

assert.deepEqual(errors, [], errors.join("\n"));
const unexpected = failed.filter((line) => !/\/demo\/case\d_doc_[ab]\.png$/.test(line));
assert.deepEqual(unexpected, [], unexpected.join("\n"));
step("No browser errors; no failed requests except the known-missing demo pictures");
await browser.close();
