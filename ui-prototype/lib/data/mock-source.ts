/**
 * MOCK DATA SOURCE — prototype only.
 *
 * Returns responses recorded from the real backend (`lib/data/fixtures/`) and
 * simulates the backend's real failure modes, so every interface state can be
 * previewed without running the service. Results are always flagged
 * `mock: true` and labeled in the interface; they are never an analysis of
 * the user's files.
 */
import {
  ComparisonError,
  normalizeReport,
  type ExampleSummary,
  type Review,
  type Upload,
} from "./contract";
import type { DataSource } from "./source-types";
import case1 from "./fixtures/case1-orphan-creation.report.json";
import case3 from "./fixtures/case3-redacted-romanization.report.json";

export const MOCK_SCENARIOS = [
  "result",
  "no-differences",
  "ocr-unavailable",
  "unreachable",
  "unreadable-image",
  "invalid-response",
] as const;
export type MockScenario = (typeof MOCK_SCENARIOS)[number];

let scenario: MockScenario = "result";
const listeners = new Set<() => void>();
export const mockScenario = {
  get: () => scenario,
  set(next: MockScenario) {
    scenario = next;
    listeners.forEach((listener) => listener());
  },
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};

/** Recorded with GET /api/demo/{case_id}; titles copied from GET /api/demo. */
const RECORDED: Record<string, { summary: ExampleSummary; report: unknown }> = {
  case1_orphan_creation: {
    summary: {
      id: "case1_orphan_creation",
      title: "Case 1 · Origin-Status Change & DOB Shift",
      subtitle:
        "Korean intake card names the birth mother; the English report calls the child an abandoned foundling",
      documentCount: 2,
    },
    report: case1,
  },
  case3_redacted_romanization: {
    summary: {
      id: "case3_redacted_romanization",
      title: "Case 3 · Heavy Redaction + Benign Romanization",
      subtitle:
        "Parents blacked out on both records; 'RHEE, Eun Jeong' is a valid spelling of 이은정",
      documentCount: 2,
    },
    report: case3,
  },
};

function wait(ms: number, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException("Aborted", "AbortError"));
    const timer = window.setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    });
  });
}

async function compare(uploads: Upload[], signal?: AbortSignal): Promise<Review> {
  await wait(2200, signal);
  switch (scenario) {
    case "ocr-unavailable":
      // Same status and message as backend/app/services/reconciliation.py.
      throw new ComparisonError("ocr-unavailable", {
        status: 503,
        detail:
          "PaddleOCR is unavailable. Install the optional OCR dependencies or use /api/reconcile/blocks and the built-in demos.",
      });
    case "unreachable":
      throw new ComparisonError("unreachable", { detail: "Failed to fetch" });
    case "unreadable-image": {
      const name = uploads[uploads.length - 1]?.filename ?? "Upload";
      throw new ComparisonError("unreadable-image", {
        status: 422,
        fileName: name,
        detail: `${name} could not be decoded as an image (UnidentifiedImageError).`,
      });
    }
    case "invalid-response":
      return normalizeReport({ unexpected: true }, { kind: "comparison", mock: true });
    case "no-differences":
      return normalizeReport(
        { ...(case3 as object), discrepancies: [] },
        { kind: "comparison", mock: true },
      );
    default:
      return normalizeReport(case1, { kind: "comparison", mock: true });
  }
}

export const mockSource: DataSource = {
  mode: "mock",
  configured: true,
  async health(signal) {
    await wait(400, signal);
    if (scenario === "unreachable")
      throw new ComparisonError("unreachable", { detail: "Failed to fetch" });
    return {
      canReadScans: scenario !== "ocr-unavailable",
      exampleCount: Object.keys(RECORDED).length,
    };
  },
  compare,
  async listExamples() {
    return Object.values(RECORDED).map((item) => item.summary);
  },
  async getExample(id, signal) {
    await wait(500, signal);
    const item = RECORDED[id];
    if (!item) throw new ComparisonError("not-found", { status: 404, detail: id });
    return normalizeReport(item.report, { kind: "example" });
  },
};
