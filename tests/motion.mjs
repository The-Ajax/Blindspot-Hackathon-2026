import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 },
  });
  await page.goto("http://localhost:3000");
  const track = page.locator(".ribbon-track");
  await page.locator(".record-ribbon").scrollIntoViewIfNeeded();
  await page.mouse.move(0, 0);
  const before = await track.evaluate((el) => getComputedStyle(el).transform);
  await page.waitForTimeout(150);
  assert.notEqual(
    await track.evaluate((el) => getComputedStyle(el).transform),
    before,
  );
  await page.getByRole("button", { name: "Pause feature animation" }).click();
  await page.mouse.move(0, 0);
  assert.equal(
    await track.evaluate((el) => getComputedStyle(el).animationPlayState),
    "paused",
  );
  await page.getByRole("button", { name: "Resume feature animation" }).click();
  await page.getByRole("button", { name: "Pause feature animation" }).blur();
  await page.mouse.move(0, 0);
  assert.equal(
    await track.evaluate((el) => getComputedStyle(el).animationPlayState),
    "running",
  );
  await page.locator("#how-it-works h2").scrollIntoViewIfNeeded();
  await page.waitForFunction(() =>
    document
      .querySelector("#how-it-works .scroll-reveal")
      .classList.contains("revealed"),
  );
  await page.emulateMedia({ reducedMotion: "reduce" });
  assert.equal(
    await track.evaluate((el) => getComputedStyle(el).animationName),
    "none",
  );
  assert.equal(
    await page
      .locator("#how-it-works .scroll-reveal")
      .evaluate((el) => getComputedStyle(el).animationName),
    "none",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    true,
  );
  assert.equal(
    await page.locator(".ribbon-group[aria-hidden=true]").isVisible(),
    false,
  );
  await page.screenshot({
    path: "/tmp/recorddiff-soft-mobile.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({
    path: "/tmp/recorddiff-soft-desktop.png",
    fullPage: true,
  });
  console.log(
    "Motion checks passed: movement, pause/resume, scroll reveal, reduced motion, mobile overflow.",
  );
} finally {
  await browser.close();
}
