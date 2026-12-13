/**
 * Backend data source: talks to the real FastAPI service (backend/app).
 * Used only when NEXT_PUBLIC_RECORDDIFF_DATA=backend and
 * NEXT_PUBLIC_API_BASE_URL are set. Endpoints and fields are unchanged from
 * the backend's own definitions.
 */
import { z } from "zod";
import {
  ComparisonError,
  errorFromResponse,
  isAbort,
  normalizeReport,
  validDate,
  type ExampleSummary,
  type ServiceHealth,
  type Upload,
} from "./contract";
import type { DataSource } from "./source-types";

const healthSchema = z.object({
  status: z.string(),
  ocr_mode: z.string(),
  demo_cases: z.number().int().nonnegative().default(0),
});

const exampleSummarySchema = z.array(
  z.object({
    case_id: z.string(),
    title: z.string(),
    subtitle: z.string().default(""),
    document_count: z.number().int(),
  }),
);

/* ------------------------------------------------------------------ */
/* HTTP                                                                */
/* ------------------------------------------------------------------ */
export function apiBase() {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL;
  return base ? base.replace(/\/$/, "") : null;
}

async function request(
  path: string,
  init: RequestInit = {},
  fileNames: string[] = [],
): Promise<unknown> {
  const base = apiBase();
  if (!base) throw new ComparisonError("not-configured");
  let response: Response;
  try {
    response = await fetch(`${base}${path}`, init);
  } catch (error) {
    if (isAbort(error)) throw error;
    throw new ComparisonError("unreachable", {
      detail: error instanceof Error ? error.message : String(error),
    });
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch (error) {
    if (isAbort(error)) throw error;
    if (response.ok)
      throw new ComparisonError("invalid-response", {
        status: response.status,
        detail: "The response was not JSON.",
      });
  }
  if (!response.ok) throw errorFromResponse(response.status, body, fileNames);
  return body;
}

export async function fetchHealth(signal?: AbortSignal): Promise<ServiceHealth> {
  const body = await request("/api/health", { signal });
  const parsed = healthSchema.safeParse(body);
  if (!parsed.success)
    throw new ComparisonError("invalid-response", {
      detail: "Unexpected /api/health response.",
    });
  return {
    canReadScans: parsed.data.ocr_mode === "paddleocr",
    exampleCount: parsed.data.demo_cases,
  };
}

export async function listExamples(signal?: AbortSignal): Promise<ExampleSummary[]> {
  const body = await request("/api/demo", { signal });
  const parsed = exampleSummarySchema.safeParse(body);
  if (!parsed.success)
    throw new ComparisonError("invalid-response", {
      detail: "Unexpected /api/demo response.",
    });
  return parsed.data.map((item) => ({
    id: item.case_id,
    title: item.title,
    subtitle: item.subtitle,
    documentCount: item.document_count,
  }));
}

export async function fetchExample(id: string, signal?: AbortSignal) {
  const body = await request(`/api/demo/${encodeURIComponent(id)}`, { signal });
  return normalizeReport(body, { kind: "example" });
}

/** Metadata entry per file, in upload order (backend DocumentMeta). */
export function uploadMetadata(uploads: Upload[]) {
  return uploads.map((upload) => ({
    title: upload.title.trim(),
    doc_type: upload.docType,
    ...(upload.date && validDate(upload.date) ? { doc_date: upload.date } : {}),
  }));
}

export async function reconcile(uploads: Upload[], signal?: AbortSignal) {
  const body = new FormData();
  for (const upload of uploads) {
    if (!upload.file)
      throw new ComparisonError("invalid-metadata", {
        detail: `The original file for ${upload.filename} is missing.`,
      });
    body.append("files", upload.file, upload.filename);
  }
  body.append("metadata", JSON.stringify(uploadMetadata(uploads)));
  const raw = await request(
    "/api/reconcile",
    { method: "POST", body, signal },
    uploads.map((upload) => upload.filename),
  );
  return normalizeReport(raw, { kind: "comparison", uploads });
}

export const backendSource: DataSource = {
  mode: "backend",
  configured: apiBase() !== null,
  health: fetchHealth,
  compare: reconcile,
  listExamples,
  getExample: fetchExample,
};
