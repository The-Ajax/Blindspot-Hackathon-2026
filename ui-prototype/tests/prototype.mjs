/**
 * Browser walkthrough of The Discretion UI prototype (mock data source).
 * Run the prototype first:  node_modules/.bin/next dev ui-prototype --webpack -p 3100
 * Then:                      node ui-prototype/tests/prototype.mjs
 * Screenshots are written to /tmp/recorddiff-prototype-shots/.
 */
import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";

const BASE = process.env.PROTOTYPE_URL ?? "http://localhost:3100";
const SHOTS = "/tmp/recorddiff-prototype-shots";
mkdirSync(SHOTS, { recursive: true });

const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 960 } });
await context.grantPermissions(["clipboard-read", "clipboard-write"]);
const page = await context.newPage();
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
page.on("console", (message) => {
  // Failed requests are checked precisely below via `missing`.
  if (message.type() === "error" && !/Failed to load resource/.test(message.text()))
    errors.push(message.text());
});
// The backend's demo cases reference /demo/case*_doc_*.png, which do not exist
// in the repository (a known gap the UI states on screen). Any other 404 fails.
const missing = new Set();
const KNOWN_MISSING = /\/demo\/case\d_doc_[ab]\.png$/;
page.on("response", (response) => {
  if (response.status() >= 400) missing.add(response.url());
});
const step = (name) => console.log(`✓ ${name}`);
const shot = (name, target = page) => target.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: false, caret: "initial" });

// A real PNG to upload (a screenshot), plus an unsupported file.
await page.goto(`${BASE}/about`);
const png = await page.screenshot({ type: "png", clip: { x: 0, y: 0, width: 600, height: 800 } });
const files = [
  { name: "korean-intake-card.png", mimeType: "image/png", buffer: png },
  { name: "english-study-report.png", mimeType: "image/png", buffer: png },
];
assert.match(await page.locator("h1").innerText(), /About The\u00a0Discretion/);
step("About page renders preserved background content");

// ---------- Landing page and navigation ----------
const nav = page.getByRole("navigation", { name: "Main" });
const current = async () => nav.locator('a[aria-current="page"]').innerText();
await page.goto(BASE);
await page
  .getByRole("heading", { level: 1, name: "See where your adoption records disagree." })
  .waitFor();
assert.equal(await current(), "Home");
await page.waitForTimeout(3000); // let the one highlight animation finish
await shot("00-landing");
await page.getByRole("link", { name: "Get started" }).click();
await page.waitForURL(`${BASE}/compare`);
assert.equal(await current(), "Compare documents");
await page.goBack();
await page.waitForURL(`${BASE}/`);
step("Home: “Get started” opens /compare; browser Back returns home");

await nav.getByRole("link", { name: "Review" }).click();
await page.waitForURL(`${BASE}/analysis`);
await page.getByRole("heading", { name: "There is nothing to review yet" }).waitFor();
assert.equal(await current(), "Review");
step("Review with nothing to review says so and offers next steps");

await page.goto(`${BASE}/review`);
await page.waitForURL(`${BASE}/analysis`);
step("The earlier /review address redirects to /analysis");

await page.goto(BASE);
await page.getByRole("button", { name: "Try an example" }).first().click();
await page.waitForURL(`${BASE}/analysis`);
await page.locator(".finding").first().waitFor();
// The workspace swaps the site header for its own toolbar; the wordmark goes home.
await page.getByRole("link", { name: /Discretion home/ }).click();
await page.waitForURL(`${BASE}/`);
await nav.getByRole("link", { name: "Review" }).click();
await page.waitForURL(`${BASE}/analysis`);
await page.locator(".finding").first().waitFor();
step("“Try an example” opens the workspace; the review is kept when moving between pages");

await page.getByRole("button", { name: "Start a new comparison" }).click();
await page.waitForURL(`${BASE}/compare`);
step("“Start a new comparison” goes to the upload page");

// ---------- Upload page ----------
await page.goto(`${BASE}/compare`);
await page.getByRole("heading", { name: "Compare documents", level: 1 }).waitFor();
assert.equal(await page.getByText(/prototype/i).count(), 0, "no prototype messaging");
assert.match(await page.locator(".compare-foot").innerText(), /v1\.0\.0/);
assert.match(await page.locator(".document-list").innerText(), /First record[\s\S]*Second record/);
await shot("01-start");
step("Upload page names the first and second record and shows the version, with no prototype messaging");

await page.getByRole("button", { name: "Compare these documents" }).click();
await page.getByText("Add at least two documents to compare.").first().waitFor();
step("Compare with no documents explains what is needed");

const input = page.locator('input[type="file"]');
await input.setInputFiles([
  ...files,
  { name: "notes.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") },
]);
await page.getByText(/“notes.pdf” is not a supported picture/).waitFor();
assert.equal(await page.locator(".document-row").count(), 2);
step("PDF rejected with a plain explanation; two PNGs added");

// Name is required: clear one and compare.
await page.locator(".document-row").nth(1).getByLabel("Document name").fill("");
await page.getByRole("button", { name: "Compare these documents" }).click();
await page.getByText("Give each document a name.").waitFor();
assert.equal(
  await page.evaluate(() => document.activeElement?.getAttribute("aria-invalid")),
  "true",
);
step("Missing name is shown inline and focus moves to the field");
await page.locator(".document-row").nth(1).getByLabel("Document name").fill("English study report");
await page.locator(".document-row").nth(0).getByLabel("Date on the document").fill("1978-03-14");
await shot("02-documents-added");

// ---------- Comparing → review ----------
await page.getByRole("button", { name: "Compare these documents" }).click();
await page.getByRole("heading", { name: "Comparing your documents…" }).waitFor();
await shot("03-comparing");
step("Comparing state shows steps and a way back");
await page.waitForURL("**/analysis");
await page.getByRole("heading", { name: "Review differences", level: 1 }).waitFor();
assert.match(await page.locator(".example-note").innerText(), /recorded sample result/);
const cards = page.locator(".finding");
assert.equal(await cards.count(), 4);
assert.equal(await page.locator(".finding.is-selected").count(), 1);
step("Mock result opens the workspace, clearly labeled, with 4 differences");

// Document left, differences right.
const docBox = await page.locator(".pane-document").boundingBox();
const diffBox = await page.locator(".pane-differences").boundingBox();
assert.ok(docBox && diffBox && docBox.x < diffBox.x, "document pane is left of differences");
await page.locator(".viewer-slot:not([hidden]) .hl.is-selected").waitFor();
assert.match(await page.locator(".finding.is-selected .urgency").innerText(), /Check this first/);
await page.waitForTimeout(800);
await shot("04-review-desktop");
const markStyle = await page
  .locator(".viewer-slot:not([hidden]) .hl.is-selected")
  .evaluate((el) => {
    const s = getComputedStyle(el);
    return { border: s.borderTopWidth, outline: s.outlineStyle, blend: s.mixBlendMode };
  });
assert.deepEqual(markStyle, { border: "0px", outline: "none", blend: "multiply" });
step("Document on the left; the first difference is highlighter-marked on the page (no outline)");

// Annotation design: a short title, and the selected number repeated in the page margin.
assert.equal(await page.locator(".finding.is-selected .finding-title").innerText(), "Family background");
assert.equal(
  await page.locator(".viewer-slot:not([hidden]) .hl-anchor-tag").first().innerText(),
  await page.locator(".finding.is-selected .finding-number").innerText(),
);
const chromeYellow = await page.evaluate(() =>
  [...document.querySelectorAll(".toolbar *, .pane-differences *")].some((el) =>
    /250, 204, 21/.test(getComputedStyle(el).backgroundColor + getComputedStyle(el).backgroundImage),
  ),
);
assert.equal(chromeYellow, false, "yellow is reserved for the document");
step("Short annotation title; its number anchors the passage; no yellow outside the page");

// Previous / next in the panel header.
await page.getByRole("button", { name: "Next difference" }).click();
assert.match(await page.locator(".finding.is-selected .finding-number").innerText(), /^2$/);
await page.getByRole("button", { name: "Previous difference" }).click();
assert.match(await page.locator(".finding.is-selected .finding-number").innerText(), /^1$/);
step("Previous and next move between differences from the panel header");

// Clicking a faint mark on the page selects that difference.
const otherMark = page.locator(".viewer-slot:not([hidden]) .hl:not(.is-selected)").first();
if (await otherMark.count()) {
  const before = await page.locator(".finding.is-selected .finding-title").innerText();
  await otherMark.click();
  const after = await page.locator(".finding.is-selected .finding-title").innerText();
  assert.notEqual(before, after);
  await page.locator(".finding").first().locator(".finding-toggle").click();
  step("Clicking a highlight on the page opens its difference");
}

// Show the other record's passage.
const otherShow = page.locator(".finding.is-selected .source-row").nth(1).getByRole("button");
const firstPressed = await page.locator(".viewer-slot:not([hidden]) .doc-switcher button[aria-pressed=true]").innerText();
await otherShow.click();
const secondPressed = await page.locator(".viewer-slot:not([hidden]) .doc-switcher button[aria-pressed=true]").innerText();
assert.notEqual(firstPressed, secondPressed);
await page.locator(".viewer-slot:not([hidden]) .hl.is-selected").waitFor();
step("“Show on page” switches to the other record and highlights its passage");

// Missing pictures are explained, not hidden.
assert.match(
  await page.locator(".viewer-slot:not([hidden]) .viewer-hint").first().innerText(),
  /pictures for this example are not available/,
);
step("Missing example pictures are stated; page drawn from text");

// Disclosures with backend guidance.
await page.locator(".finding.is-selected").getByText("More about this difference").click();
await page.locator(".finding.is-selected").getByText("What you could do next").waitFor();
await page.getByRole("button", { name: "Copy question" }).click();
await page.getByRole("button", { name: "Copied" }).waitFor();
step("Explanation, next step and question live behind one disclosure (copy works)");

// Note + mark as looked at → focus moves to the next difference.
await page.locator(".finding.is-selected").getByText("Add a note").click();
await page.locator(".finding.is-selected textarea").fill("Ask the agency for the intake file.");
await page.getByRole("button", { name: "Mark reviewed and go to next" }).click();
assert.match(await page.locator(".progress-text").innerText(), /1 of 4 reviewed/);
const focused = await page.evaluate(() => document.activeElement?.textContent ?? "");
assert.match(focused, /Difference 2 of 4/);
step("Marking moves focus to the next difference and updates progress");

// Keyboard: open difference 3 with the keyboard.
await page.keyboard.press("Tab");
await page.locator(".finding").nth(2).locator(".finding-toggle").focus();
await page.keyboard.press("Enter");
assert.equal(await page.locator(".finding").nth(2).getAttribute("class"), "finding is-selected");
step("Differences can be opened with the keyboard");

// Divider resizes with arrow keys.
const before = await page.locator(".pane-document").boundingBox();
await page.locator(".divider").focus();
await page.keyboard.press("ArrowRight");
await page.keyboard.press("ArrowRight");
const after = await page.locator(".pane-document").boundingBox();
assert.ok(after.width > before.width, "divider widens the document pane");
step("Panel divider is keyboard-operable");

// Filter.
const filters = page.getByRole("group", { name: "Show differences" });
await filters.getByRole("button", { name: /^Reviewed/ }).click();
assert.equal(await cards.count(), 1);
await filters.getByRole("button", { name: /^All/ }).click();
assert.equal(await cards.count(), 4);
step("Filter tabs show only reviewed differences, then all again");

// ---------- Marks and notes survive navigation ----------
await page.getByRole("link", { name: "Change documents" }).click();
await page.waitForURL(`${BASE}/compare`);
await nav.getByRole("link", { name: "Review" }).click();
await page.waitForURL("**/analysis");
assert.match(await page.locator(".progress-text").innerText(), /1 of 4 reviewed/);
await page.locator(".finding").nth(0).locator(".finding-toggle").click();
assert.equal(
  await page.locator(".finding.is-selected textarea").inputValue(),
  "Ask the agency for the intake file.",
);
step("Review marks and notes survive navigation");

// Changing documents warns before discarding the review.
await page.getByRole("link", { name: "Change documents" }).click();
await page.waitForURL(`${BASE}/compare`);
await page.getByRole("button", { name: /^Remove / }).first().click();
const dialog = page.locator("dialog.confirm-dialog");
await dialog.waitFor();
assert.match(await dialog.innerText(), /1 mark and 1 note/);
await shot("05-confirm-discard");
await dialog.getByRole("button", { name: "Keep my review" }).click();
assert.equal(await page.locator(".document-row").count(), 2);
step("Changing documents asks first, naming what would be lost; Keep preserves everything");

// ---------- Error states (mock scenarios) ----------
async function scenario(label) {
  const controls = page.locator(".prototype-controls");
  if (!(await controls.evaluate((el) => el.open))) await controls.locator("summary").click();
  await page.getByLabel("When I press Compare, show").selectOption({ label });
}
await scenario("Service cannot read pictures");
await page.getByText(/cannot read pictures of documents yet/).first().waitFor();
await page.getByRole("button", { name: "Compare these documents" }).click();
await dialog.waitFor();
await dialog.getByRole("button", { name: "Yes, change documents" }).click();
await page.locator(".error-panel").waitFor({ timeout: 10000 });
assert.match(await page.locator(".error-panel").innerText(), /Your documents are still here/);
assert.equal(await page.locator(".document-row").count(), 2);
await shot("06-error-ocr");
step("OCR unavailable: plain explanation, documents kept, example offered");

await scenario("A picture the service cannot open");
await page.getByRole("button", { name: "Try again" }).click();
await page.locator(".document-row.has-error").waitFor({ timeout: 10000 });
assert.match(await page.locator(".error-panel").innerText(), /english-study-report.png/);
step("Unreadable picture: the named file's row is marked");

await scenario("Service not responding");
await page.getByText(/not responding/).first().waitFor();
await page.getByRole("button", { name: "Try again" }).click();
await page.locator(".error-panel").getByText(/could not reach the comparison service/).waitFor({ timeout: 10000 });
step("Unreachable service explained with retry");

await scenario("Results The\u00a0Discretion cannot read");
await page.getByRole("button", { name: "Try again" }).click();
await page.locator(".error-panel").getByText(/cannot read/).waitFor({ timeout: 10000 });
await page.locator(".error-panel summary").click();
assert.match(await page.locator(".helper-details").innerText(), /documents|expected/i);
step("Invalid response: no results shown, technical detail only on demand");

await scenario("A result with no differences");
await page.getByRole("button", { name: "Try again" }).click();
await page.waitForURL("**/analysis");
await page.getByRole("heading", { name: "No differences were found" }).waitFor();
await page.locator("summary", { hasText: "Things that match" }).click();
assert.ok((await page.locator(".match-list li").count()) > 0);
await shot("07-no-differences");
step("Empty result explained; matches still available");

// Start over asks first (documents would be removed).
await page.getByRole("button", { name: "Start a new comparison" }).first().click();
await dialog.waitFor();
await dialog.getByRole("button", { name: "Yes, clear it" }).click();
await page.waitForURL(`${BASE}/compare`);
assert.equal(await page.locator(".document-row").count(), 0);
step("Start over confirms, then clears the session");

// ---------- Examples ----------
await scenario("A result with differences");
await page.getByRole("button", { name: /Case 3/ }).click();
await page.waitForURL("**/analysis");
assert.match(await page.locator(".example-note").innerText(), /made-up example/);
assert.ok((await page.locator(".viewer-slot:not([hidden]) .redaction").count()) > 0);
// D-004 has no location on the first record.
await page.locator(".finding").nth(3).locator(".finding-toggle").click();
await page.locator(".finding.is-selected .no-location").first().waitFor();
await page.locator(".finding.is-selected").getByRole("button", { name: /Open this page/ }).click();
await page.locator(".viewer-slot:not([hidden]) .viewer-notice").waitFor();
await page.waitForTimeout(500);
await shot("08-no-location");
step("A difference without a location says so and points to the page text");

// Finish: mark all as looked at.
await page.locator(".finding").nth(0).locator(".finding-toggle").click();
for (let i = 0; i < 4; i++) {
  await page.locator(".finding.is-selected").getByRole("button", { name: /^Mark reviewed/ }).click();
}
await page.getByText("You have reviewed all 4 differences").waitFor();
await shot("09-finished");
step("Finish state appears when every difference is looked at");

// Print layout contains the report.
await page.emulateMedia({ media: "print" });
assert.ok(await page.locator(".print-report").isVisible());
assert.ok(!(await page.locator(".review-main").isVisible()));
await page.emulateMedia({ media: "screen" });
step("Print layout shows the report and hides the interface");

// Offline example shows a real picture with the highlight.
await page.getByRole("button", { name: "Start a new comparison" }).first().click();
await dialog.getByRole("button", { name: "Yes, clear it" }).click();
await page.getByRole("button", { name: /Realistic fictional document pair/ }).click();
await page.waitForURL("**/analysis");
await page.locator(".viewer-slot:not([hidden]) img").waitFor();
await page.locator(".viewer-slot:not([hidden]) .hl.is-selected").waitFor();
await page.waitForTimeout(600);
await shot("10-offline-example");
step("Offline example: highlight drawn on the actual page picture");

// ---------- Readability checks ----------
const smallest = await page.evaluate(() => {
  let min = 99;
  for (const el of document.querySelectorAll("body *")) {
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    const hasText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!hasText || !rect.width || style.visibility === "hidden" || el.closest(".text-layout, .visually-hidden, .print-report")) continue;
    min = Math.min(min, parseFloat(style.fontSize));
  }
  return min;
});
assert.ok(smallest >= 16, `smallest interface text ${smallest}px`);
const smallTargets = await page.evaluate(() =>
  [...document.querySelectorAll("button, a, select, summary, input")]
    .filter((el) => el.getBoundingClientRect().width && !el.closest(".visually-hidden, .skip-link"))
    .filter((el) => {
      const r = el.getBoundingClientRect();
      if (el.matches("input[type=checkbox], input[type=radio]")) return false;
      // Page highlights are a pointer shortcut; the same action is in the list.
      return r.height < 44 && !el.matches(".brand, .hl");
    })
    .map((el) => `${el.tagName}.${el.className}:${Math.round(el.getBoundingClientRect().height)}`),
);
assert.deepEqual(smallTargets, [], `targets under 44px: ${smallTargets.join(", ")}`);
step(`Smallest interface text ${smallest}px; all controls ≥ 44px tall`);

// ---------- Compare page: two independent upload areas ----------
{
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const cp = await ctx.newPage();
  cp.on("pageerror", (error) => errors.push(error.message));
  await cp.goto(`${BASE}/compare`);
  const areas = cp.locator(".document-list > li");
  const [chooser2] = await Promise.all([
    cp.waitForEvent("filechooser"),
    cp.locator(".drop-area", { hasText: "Second record" }).click(),
  ]);
  await chooser2.setFiles([files[1]]);
  await cp.locator(".document-row").waitFor();
  assert.ok(await areas.nth(0).evaluate((el) => el.classList.contains("document-slot")));
  assert.match(await areas.nth(1).innerText(), /Second record[\s\S]*english-study-report/);
  const [chooser1] = await Promise.all([
    cp.waitForEvent("filechooser"),
    cp.locator(".drop-area", { hasText: "First record" }).click(),
  ]);
  await chooser1.setFiles([files[0]]);
  await cp.locator(".document-row").nth(1).waitFor();
  assert.match(await areas.nth(0).innerText(), /First record[\s\S]*korean-intake-card/);
  assert.match(await areas.nth(1).innerText(), /english-study-report/);
  step("Each upload area opens its own picker; filling the second first keeps it on the right");

  const first = cp.locator(".document-row").nth(0);
  await first.getByLabel("Document name").fill("Korean intake card");
  const [chooser3] = await Promise.all([
    cp.waitForEvent("filechooser"),
    first.getByRole("button", { name: /^Replace the picture/ }).click(),
  ]);
  assert.equal(chooser3.isMultiple(), false);
  await chooser3.setFiles([{ ...files[0], name: "rescan.png" }]);
  await first.getByText("rescan.png").waitFor();
  assert.equal(await first.getByLabel("Document name").inputValue(), "Korean intake card");
  assert.equal(await cp.locator(".document-row").count(), 2);
  step("Replace swaps the picture and keeps the name someone typed");
  await cp.waitForFunction(() =>
    [...document.querySelectorAll(".document-thumb img")].every((img) => img.complete),
  );
  await cp.evaluate(() => window.scrollTo(0, 0));
  const button = await cp.getByRole("button", { name: "Compare these documents" }).boundingBox();
  assert.ok(button && button.y + button.height <= 800, `Compare button visible without scrolling at 1280×800 (${JSON.stringify(button)})`);


  // Drop onto the "Add another record" strip.
  await cp.evaluate(() => {
    const target = document.querySelector(".is-more .drop-area");
    const data = new DataTransfer();
    data.items.add(new File([new Uint8Array([137, 80, 78, 71])], "third.png", { type: "image/png" }));
    for (const type of ["dragover", "drop"])
      target.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: data }));
  });
  await cp.locator(".document-row").nth(2).getByText("third.png").waitFor();
  step("Dropping pictures onto an area adds them; with two records the Compare button is on screen at 1280×800");
  await ctx.close();
}

// ---------- Mobile ----------
const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
const phone = await mobile.newPage();
phone.on("pageerror", (error) => errors.push(error.message));
await phone.goto(`${BASE}/compare`);
await phone.getByRole("button", { name: /Realistic fictional document pair/ }).click();
await phone.waitForURL("**/analysis");
await phone.getByRole("tab", { name: /Differences/ }).waitFor();
assert.equal(await phone.getByRole("tab", { name: /Differences/ }).getAttribute("aria-selected"), "true");
assert.ok(!(await phone.locator(".pane-document").isVisible()));
await shot("11-mobile-differences", phone);
await phone.locator(".finding.is-selected .source-row").first().getByRole("button").click();
assert.equal(await phone.getByRole("tab", { name: "Document" }).getAttribute("aria-selected"), "true");
await phone.locator(".viewer-slot:not([hidden]) .hl.is-selected").waitFor();
await phone.waitForTimeout(600);
await shot("12-mobile-document", phone);
await phone.locator(".back-bar button").click();
assert.equal(await phone.getByRole("tab", { name: /Differences/ }).getAttribute("aria-selected"), "true");
const overflow = await phone.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
assert.ok(overflow <= 1, `no horizontal page scroll on mobile (${overflow}px)`);
step("Mobile: tabs switch between differences and the page; back bar returns; no sideways scroll");
await phone.goto(BASE);
await phone.waitForTimeout(3000);
const phoneOverflow = await phone.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
assert.ok(phoneOverflow <= 1, `no horizontal scroll on the mobile home page (${phoneOverflow}px)`);
await shot("13-mobile-home", phone);
await phone.goto(`${BASE}/compare`);
await shot("14-mobile-compare", phone);

// Reduced motion.
const calm = await browser.newContext({ reducedMotion: "reduce" });
const calmPage = await calm.newPage();
await calmPage.goto(`${BASE}/compare`);
await calmPage.getByRole("button", { name: /Realistic fictional document pair/ }).click();
await calmPage.waitForURL("**/analysis");
const motion = await calmPage
  .locator(".hl")
  .first()
  .evaluate((el) => [getComputedStyle(el).animationName, getComputedStyle(el).transitionDuration]);
assert.deepEqual(motion, ["none", "0s"]);
step("Reduced motion: highlights have no animation or transition");

assert.deepEqual(errors, [], `browser errors: ${errors.join("\n")}`);
const unexpected = [...missing].filter((url) => !KNOWN_MISSING.test(url) && !/favicon/.test(url));
assert.deepEqual(unexpected, [], `unexpected failed requests: ${unexpected.join(", ")}`);
step(`No browser errors; only known-missing demo pictures failed (${[...missing].length})`);
await browser.close();
console.log(`\nAll prototype checks passed. Screenshots: ${SHOTS}`);
