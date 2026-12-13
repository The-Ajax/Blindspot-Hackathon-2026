import { chromium } from "@playwright/test";
import assert from "node:assert/strict";

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1360, height: 900 } });
const errors = [];
page.on("pageerror", (error) => errors.push(error.message));
await page.goto("http://localhost:3000");
const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aG1sAAAAASUVORK5CYII=",
  "base64",
);
await page.locator("input[type=file]").setInputFiles([
  { name: "intake.png", mimeType: "image/png", buffer: png },
  { name: "summary.png", mimeType: "image/png", buffer: png },
]);
await page.getByRole("button", { name: "Compare records" }).click();
await page
  .getByRole("alert")
  .filter({ hasText: /currently needs an issue date/ })
  .waitFor();
assert.equal(await page.locator(".simple-document-row").count(), 2);
await page.locator('input[type="date"]').nth(0).fill("1984-03-15");
await page.locator('input[type="date"]').nth(1).fill("1984-06-01");

// The comparison state is indeterminate and can be safely cancelled.
await page.route("**/api/reconcile", async (route) => {
  await new Promise((resolve) => setTimeout(resolve, 900));
  await route.fulfill({ status: 503, body: "Unavailable" });
});
await page.getByRole("button", { name: "Compare records" }).click();
await page.getByRole("heading", { name: "Comparing your records…" }).waitFor();
assert.doesNotMatch(
  await page.locator(".comparison-state").innerText(),
  /\d+%/,
);
await page.getByRole("button", { name: "Back to documents" }).click();
await page.getByRole("heading", { name: "Add documents" }).waitFor();
assert.equal(await page.locator(".simple-document-row").count(), 2);
await page.unroute("**/api/reconcile");

// A failed real request keeps user files and offers a retry without demo results.
await page.route("**/api/reconcile", (route) => route.abort());
await page.getByRole("button", { name: "Compare records" }).click();
await page
  .getByRole("alert")
  .filter({ hasText: /could not reach the comparison service/ })
  .waitFor();
assert.equal(await page.locator(".simple-document-row").count(), 2);
await page.unroute("**/api/reconcile");

const docs = [
  {
    doc_id: "doc_1",
    title: "Korean intake record",
    doc_date: "1984-03-15",
    entities: {},
    ocr_blocks: [
      {
        block_id: 0,
        text: "생년월일: 1984년 3월 12일",
        bbox: { x: 0.12, y: 0.38, w: 0.76, h: 0.07 },
      },
    ],
  },
  {
    doc_id: "doc_2",
    title: "Overseas adoption summary",
    doc_date: "1984-06-01",
    entities: {},
    ocr_blocks: [
      {
        block_id: 0,
        text: "Date of birth: May 1, 1984",
        bbox: { x: 0.12, y: 0.38, w: 0.76, h: 0.07 },
      },
    ],
  },
];
const response = {
  documents: docs,
  report: {
    timeline: docs.map((doc) => ({
      doc_id: doc.doc_id,
      title: doc.title,
      date: doc.doc_date,
    })),
    discrepancy_count: 1,
    discrepancies: [
      {
        field: "DOB",
        category: "DOB_ALTERATION",
        explanation: "These records list different dates.",
        source_a: {
          doc_id: "doc_1",
          value: "March 12, 1984",
          bbox: { x: 0.12, y: 0.38, w: 0.76, h: 0.07 },
        },
        source_b: {
          doc_id: "doc_2",
          value: "May 1, 1984",
          bbox: { x: 0.12, y: 0.38, w: 0.76, h: 0.07 },
        },
      },
    ],
  },
};
let requestBody = "";
await page.route("**/api/reconcile", async (route) => {
  requestBody = route.request().postData() ?? "";
  await route.fulfill({ json: response });
});
await page.getByRole("button", { name: "Try again" }).click();
await page.waitForURL("**/analysis");
await page
  .getByRole("heading", { name: "Birth dates are different" })
  .waitFor();
assert.match(requestBody, /intake\.png/);
assert.equal(await page.locator(".example-session-banner").count(), 0);
assert.equal(await page.locator(".documents-panel").count(), 1);
assert.deepEqual(errors, []);
console.log(
  "Backend adapter checks passed: optional-date contract feedback, indeterminate loading/cancel, preserved request errors and retry, request mapping, and real-result rendering.",
);
await browser.close();
