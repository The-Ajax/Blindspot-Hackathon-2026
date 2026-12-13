import { chromium } from "@playwright/test";
import assert from "node:assert/strict";

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
await page.goto("http://localhost:3000");

// The upload screen explains the optional date and requires two images.
assert.match(
  await page.locator("body").innerText(),
  /Add your adoption records/,
);
await page.getByRole("button", { name: "Compare records" }).click();
assert.match(
  await page.getByRole("status").innerText(),
  /at least two documents/,
);

// The fictional fixture is explicitly separate and opens the two-panel review.
await page.getByRole("button", { name: "Try an example" }).click();
await page.waitForURL("**/analysis");
await page.getByRole("heading", { name: "Differences to review" }).waitFor();
assert.equal(await page.locator(".documents-panel").count(), 1);
assert.equal(await page.locator(".differences-panel").count(), 1);
assert.match(
  await page.locator(".example-session-banner").innerText(),
  /Fictional example/,
);
assert.match(
  await page.locator(".finding-detail h2").innerText(),
  /Birth dates are different/,
);
const tracks = await page.locator(".review-workspace").evaluate((el) => {
  const style = getComputedStyle(el);
  return {
    template: style.gridTemplateColumns,
    width: el.getBoundingClientRect().width,
  };
});
assert.ok(tracks.template.length > 0);
assert.equal(await page.locator(".finding-detail").count(), 1);

// Both source actions select the matching image and retain a correctly aligned highlight.
await page.getByRole("button", { name: "Show in document" }).nth(1).click();
assert.equal(await page.locator("#document-select").inputValue(), "doc_2");
await page.locator(".scan img:visible").evaluate((img) => img.decode());
const aligned = await page
  .locator(".document-instance:visible .scan")
  .evaluate((el) => {
    const image = el.querySelector("img").getBoundingClientRect();
    const highlight = el.querySelector(".highlight").getBoundingClientRect();
    return Math.abs((highlight.x - image.x) / image.width - 0.12) < 0.02;
  });
assert.ok(aligned);
await page.getByRole("button", { name: "Make larger" }).click();
assert.equal(
  await page
    .locator(".viewer-toolbar:visible")
    .innerText()
    .then((text) => text.includes("120%")),
  true,
);
await page.getByRole("button", { name: "Fit document" }).click();
await page.getByRole("button", { name: "Next difference" }).click();
assert.match(
  await page.locator(".finding-detail h2").innerText(),
  /Family backgrounds are different/,
);
await page.getByRole("button", { name: "View all differences" }).click();
await page.getByRole("button", { name: /Difference 1/ }).click();
await page
  .locator("#review-note")
  .fill("Ask the record provider about this date.");
await page.getByRole("checkbox", { name: /Mark as reviewed/ }).check();
assert.match(await page.locator(".review-status").innerText(), /Reviewed/);

// Browser print contains a readable report, and the fictional report is labeled.
await page.emulateMedia({ media: "print" });
assert.equal(await page.locator(".print-report").isVisible(), true);
assert.match(
  await page.locator(".print-report").innerText(),
  /Fictional example/,
);
assert.match(
  await page.locator(".print-report").innerText(),
  /Ask the record provider/,
);
await page.emulateMedia({ media: "screen" });

// Mobile begins on the difference; source actions switch to documents and back.
await page.setViewportSize({ width: 390, height: 844 });
assert.equal(
  await page
    .locator('.mobile-review-tabs [role="tab"]')
    .nth(1)
    .getAttribute("aria-selected"),
  "false",
);
await page.getByRole("button", { name: "Show in document" }).first().click();
assert.equal(
  await page
    .locator('.mobile-review-tabs [role="tab"]')
    .nth(1)
    .getAttribute("aria-selected"),
  "true",
);
await page.getByRole("button", { name: "Back to difference" }).click();
assert.equal(
  await page
    .locator('.mobile-review-tabs [role="tab"]')
    .nth(0)
    .getAttribute("aria-selected"),
  "true",
);
assert.ok(
  await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
);

// Start over requires confirmation and returns to an empty add-documents screen.
page.once("dialog", (dialog) => dialog.accept());
await page.getByRole("button", { name: "Start over" }).click();
await page.waitForURL("http://localhost:3000/#upload");
await page.getByRole("heading", { name: "Add documents" }).waitFor();

// A real upload with no configured API stays a real upload and never receives demo findings.
const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aG1sAAAAASUVORK5CYII=",
  "base64",
);
await page.locator("input[type=file]").setInputFiles([
  { name: "korean.png", mimeType: "image/png", buffer: png },
  { name: "english.png", mimeType: "image/png", buffer: png },
]);
await page.getByRole("button", { name: "Remove document" }).last().click();
assert.equal(await page.locator(".simple-document-row").count(), 1);
await page
  .locator("input[type=file]")
  .setInputFiles([{ name: "english.png", mimeType: "image/png", buffer: png }]);
await page.getByRole("button", { name: "Compare records" }).click();
await page
  .getByRole("alert")
  .filter({ hasText: /not connected yet/ })
  .waitFor();
assert.equal(await page.locator(".simple-document-row").count(), 2);
assert.equal(await page.locator(".finding-detail").count(), 0);
await page.getByRole("button", { name: "Back to documents" }).click();
assert.equal(await page.locator(".simple-document-row").count(), 2);
assert.deepEqual(errors, []);
console.log(
  "Browser checks passed: upload validation, separate demo, two-panel review, source switching/highlighting, zoom, notes/review state, print, mobile tabs, and start-over confirmation.",
);
await browser.close();
