/**
 * Data contract for The Discretion prototype.
 *
 * PROTOTYPE NOTE: this file only DESCRIBES the backend's response shape so the
 * interface can be built against it. It does not change any backend contract.
 * Source of truth: backend/app/schemas.py on origin/main (ReconcileReport).
 *
 * The Zod schemas below mirror backend/app/schemas.py (ReconcileReport and
 * friends). They are intentionally tolerant of extra fields so additive
 * backend changes do not break the UI, but strict about the references the UI
 * depends on (document ids, evidence boxes).
 *
 * Components never read raw backend fields: `normalizeReport` turns a report
 * into the `Review` view model used by the interface.
 */
import { z } from "zod";

/* ------------------------------------------------------------------ */
/* Upload rules (mirror backend defaults in backend/app/config.py and  */
/* services/reconciliation.py). The backend does not expose these yet; */
/* see ui-prototype/README.md (backend dependencies).                                     */
/* ------------------------------------------------------------------ */
export const ACCEPTED_TYPES = [
  "image/png",
  "image/jpeg",
  "image/tiff",
  "image/webp",
] as const;
export const ACCEPT_ATTRIBUTE = `${ACCEPTED_TYPES.join(",")},.png,.jpg,.jpeg,.tif,.tiff,.webp`;
export const MIN_FILES = 2;
export const MAX_FILES = 8;
export const MAX_FILE_BYTES = 15 * 1024 * 1024;

export const DOC_TYPES = [
  "OTHER",
  "FAMILY_REGISTRY",
  "AGENCY_INTAKE",
  "CERTIFICATE_OF_ADOPTION",
  "CHILD_STUDY_REPORT",
] as const;
export type DocType = (typeof DOC_TYPES)[number];

/* ------------------------------------------------------------------ */
/* Backend schemas                                                     */
/* ------------------------------------------------------------------ */
const unit = z.number().min(0).max(1);
const rawBox = z.object({ x: unit, y: unit, w: unit, h: unit });
export type Box = z.infer<typeof rawBox>;

const ocrBlock = z.object({
  id: z.string(),
  text: z.string(),
  bbox: rawBox.nullish(),
  confidence: z.number().min(0).max(1).optional(),
  block_type: z.string().default("TEXT"),
});

const entity = z.object({
  id: z.string(),
  label: z.string(),
  field: z.string(),
  value: z.string(),
  bbox: rawBox.nullish(),
  block_id: z.string().nullish(),
  confidence: z.number().optional(),
});

const processedDocument = z.object({
  doc_id: z.string().min(1),
  title: z.string(),
  doc_type: z.string().default("OTHER"),
  doc_date: z.string().nullish(),
  language: z.string().default("mixed"),
  page_width: z.number().positive(),
  page_height: z.number().positive(),
  image_url: z.string().nullish(),
  ocr_blocks: z.array(ocrBlock),
  entities: z.array(entity).default([]),
  redaction_boxes: z.array(rawBox).default([]),
  full_text: z.string().default(""),
});

const sourceRef = z.object({
  doc_id: z.string(),
  doc_title: z.string(),
  value: z.string(),
  bbox: rawBox.nullish(),
  entity_id: z.string().nullish(),
});

const discrepancy = z.object({
  id: z.string().min(1),
  field: z.string(),
  fact_key: z.string(),
  category: z.string(),
  severity: z.string(),
  confidence: z.number().min(0).max(1),
  pattern: z.string(),
  title: z.string(),
  explanation: z.string(),
  recommended_action: z.string(),
  follow_up_question: z.string(),
  source_a: sourceRef,
  source_b: sourceRef,
  is_consecutive: z.boolean().optional(),
  detector: z.string().optional(),
});

const timelineNode = z.object({
  doc_id: z.string(),
  title: z.string(),
  doc_type: z.string().optional(),
  doc_date: z.string().nullish(),
  order: z.number(),
  origin_state: z.string().optional(),
  facts: z.record(z.string(), z.string()).default({}),
});

const timelineEdge = z.object({
  source_doc_id: z.string(),
  target_doc_id: z.string(),
  edge_type: z.string(),
  days_elapsed: z.number().nullish(),
});

export const reportSchema = z.object({
  case_id: z.string(),
  case_title: z.string().nullish(),
  generated_at: z.string(),
  overall_risk_level: z.string(),
  risk_score: z.number(),
  executive_summary: z.string(),
  model_status: z.object({
    model_mode: z.string(),
    ocr_mode: z.string(),
    ner_mode: z.string(),
    discrepancy_mode: z.string(),
  }),
  timeline: z.object({
    nodes: z.array(timelineNode),
    edges: z.array(timelineEdge),
    state_transitions: z.array(z.string()).default([]),
  }),
  documents: z.array(processedDocument).min(2),
  discrepancies: z.array(discrepancy),
  verified_matches: z.array(discrepancy).default([]),
});
export type RawReport = z.infer<typeof reportSchema>;

/* ------------------------------------------------------------------ */
/* View model                                                          */
/* ------------------------------------------------------------------ */
export type Upload = {
  id: string;
  file?: File;
  /** Object URL for the local preview; null when the browser cannot show it. */
  url: string;
  title: string;
  /** YYYY-MM-DD or "" when unknown. */
  date: string;
  docType: DocType;
  filename: string;
  mimeType: string;
};

export type PageImage = {
  url: string;
  origin: "your-file" | "example";
  mimeType?: string;
};

export type TextBlock = {
  id: string;
  text: string;
  box: Box | null;
  isRedaction: boolean;
  confidence?: number;
};

export type ReviewDocument = {
  id: string;
  /** Position in the original request / report, starting at 0. */
  index: number;
  title: string;
  docType: string;
  docDate: string | null;
  language: string;
  pageWidth: number;
  pageHeight: number;
  image: PageImage | null;
  blocks: TextBlock[];
  redactions: Box[];
  fullText: string;
  /** entity id -> OCR block id, used to point at text when no box exists. */
  entityBlocks: Record<string, string>;
};

export type Source = {
  docId: string;
  docTitle: string;
  value: string;
  box: Box | null;
  /** OCR block that contained the value, when the backend linked one. */
  blockId: string | null;
};

export type Finding = {
  id: string;
  field: string;
  factKey: string;
  category: string;
  severity: string;
  pattern: string;
  confidence: number;
  title: string;
  explanation: string;
  recommendedAction: string;
  followUpQuestion: string;
  a: Source;
  b: Source;
};

export type Review = {
  kind: "comparison" | "example";
  /** Offline example bundled with the frontend (no backend involved). */
  offline: boolean;
  /** Prototype only: a recorded result standing in for a real comparison. */
  mock: boolean;
  caseId: string;
  caseTitle: string | null;
  generatedAt: string;
  summary: string;
  overallLevel: string;
  modes: { ocr: string; ner: string; discrepancy: string; model: string };
  documents: ReviewDocument[];
  findings: Finding[];
  matches: Finding[];
  timeline: {
    docId: string;
    title: string;
    docDate: string | null;
    order: number;
    facts: Record<string, string>;
  }[];
};

export type ServiceHealth = {
  /** Uploaded scans can be read (PaddleOCR installed on the backend). */
  canReadScans: boolean;
  exampleCount: number;
};

export type ExampleSummary = {
  id: string;
  title: string;
  subtitle: string;
  documentCount: number;
};

/* ------------------------------------------------------------------ */
/* Errors                                                              */
/* ------------------------------------------------------------------ */
export type ErrorKind =
  | "not-configured"
  | "unreachable"
  | "ocr-unavailable"
  | "file-type"
  | "file-too-large"
  | "file-count"
  | "unreadable-image"
  | "invalid-metadata"
  | "invalid-response"
  | "not-found"
  | "server";

export class ComparisonError extends Error {
  readonly kind: ErrorKind;
  /** Upload filename the backend named in its message, if any. */
  readonly fileName?: string;
  readonly status?: number;
  /** Technical detail for helpers; never shown as the main message. */
  readonly detail?: string;
  constructor(
    kind: ErrorKind,
    options: {
      fileName?: string;
      status?: number;
      detail?: string;
    } = {},
  ) {
    super(options.detail ?? kind);
    this.name = "ComparisonError";
    this.kind = kind;
    this.fileName = options.fileName;
    this.status = options.status;
    this.detail = options.detail;
  }
}

export function isAbort(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

function detailText(body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object" && "message" in detail)
      return String((detail as { message: unknown }).message);
    return JSON.stringify(detail);
  }
  return "";
}

/** Maps a FastAPI error response to a ComparisonError the UI can explain. */
export function errorFromResponse(
  status: number,
  body: unknown,
  fileNames: string[] = [],
): ComparisonError {
  const detail = detailText(body);
  const fileName = fileNames
    .filter((name) => name && detail.includes(name))
    .sort((a, b) => b.length - a.length)[0];
  const opts = { status, detail: detail || `HTTP ${status}`, fileName };
  if (status === 503) return new ComparisonError("ocr-unavailable", opts);
  if (status === 415) return new ComparisonError("file-type", opts);
  if (status === 413) return new ComparisonError("file-too-large", opts);
  if (status === 404) return new ComparisonError("not-found", opts);
  if (status === 400 && /at least|at most/i.test(detail))
    return new ComparisonError("file-count", opts);
  if (status === 422 && /could not be decoded/i.test(detail))
    return new ComparisonError("unreadable-image", opts);
  if (status === 422) return new ComparisonError("invalid-metadata", opts);
  return new ComparisonError("server", opts);
}

/* ------------------------------------------------------------------ */
/* Normalization                                                       */
/* ------------------------------------------------------------------ */
function cleanBox(box: Box | null | undefined): Box | null {
  if (!box) return null;
  if (box.w <= 0 || box.h <= 0) return null;
  if (box.x + box.w > 1.001 || box.y + box.h > 1.001) return null;
  return box;
}

export function validDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return (
    !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value
  );
}

type NormalizeOptions = {
  kind: Review["kind"];
  offline?: boolean;
  mock?: boolean;
  /**
   * For comparisons: local previews in request order. The backend returns
   * documents in upload order with generated ids (doc_<uuid>), so documents
   * are matched by position, never by id.
   */
  uploads?: Pick<Upload, "url" | "mimeType">[];
};

export function normalizeReport(raw: unknown, options: NormalizeOptions): Review {
  const parsed = reportSchema.safeParse(raw);
  if (!parsed.success)
    throw new ComparisonError("invalid-response", {
      detail: parsed.error.issues
        .slice(0, 3)
        .map((issue) => `${issue.path.join(".")}: ${issue.message}`)
        .join("; "),
    });
  const report = parsed.data;
  const { uploads } = options;

  if (uploads && report.documents.length !== uploads.length)
    throw new ComparisonError("invalid-response", {
      detail: `Sent ${uploads.length} documents but received ${report.documents.length}.`,
    });
  const ids = new Set(report.documents.map((doc) => doc.doc_id));
  if (ids.size !== report.documents.length)
    throw new ComparisonError("invalid-response", {
      detail: "Duplicate document ids in the report.",
    });

  const documents: ReviewDocument[] = report.documents.map((doc, index) => {
    const upload = uploads?.[index];
    const image: PageImage | null = upload
      ? upload.url
        ? { url: upload.url, origin: "your-file", mimeType: upload.mimeType }
        : null
      : doc.image_url
        ? { url: doc.image_url, origin: "example" }
        : null;
    const entityBlocks: Record<string, string> = {};
    for (const item of doc.entities)
      if (item.block_id) entityBlocks[item.id] = item.block_id;
    return {
      id: doc.doc_id,
      index,
      title: doc.title,
      docType: doc.doc_type,
      docDate: doc.doc_date && validDate(doc.doc_date) ? doc.doc_date : null,
      language: doc.language,
      pageWidth: doc.page_width,
      pageHeight: doc.page_height,
      image,
      blocks: doc.ocr_blocks.map((block) => ({
        id: block.id,
        text: block.text,
        box: cleanBox(block.bbox),
        isRedaction: block.block_type === "REDACTED_REGION",
        confidence: block.confidence,
      })),
      redactions: doc.redaction_boxes
        .map((box) => cleanBox(box))
        .filter((box): box is Box => box !== null),
      fullText: doc.full_text,
      entityBlocks,
    };
  });
  const byId = new Map(documents.map((doc) => [doc.id, doc]));

  const toFinding = (item: z.infer<typeof discrepancy>): Finding => {
    const source = (ref: z.infer<typeof sourceRef>): Source => {
      const doc = byId.get(ref.doc_id);
      if (!doc)
        throw new ComparisonError("invalid-response", {
          detail: `Finding ${item.id} refers to unknown document ${ref.doc_id}.`,
        });
      return {
        docId: ref.doc_id,
        docTitle: ref.doc_title || doc.title,
        value: ref.value,
        box: cleanBox(ref.bbox),
        blockId: ref.entity_id ? (doc.entityBlocks[ref.entity_id] ?? null) : null,
      };
    };
    return {
      id: item.id,
      field: item.field,
      factKey: item.fact_key,
      category: item.category,
      severity: item.severity,
      pattern: item.pattern,
      confidence: item.confidence,
      title: item.title,
      explanation: item.explanation,
      recommendedAction: item.recommended_action,
      followUpQuestion: item.follow_up_question,
      a: source(item.source_a),
      b: source(item.source_b),
    };
  };

  const findings = report.discrepancies.map(toFinding);
  if (new Set(findings.map((finding) => finding.id)).size !== findings.length)
    throw new ComparisonError("invalid-response", {
      detail: "Duplicate finding ids in the report.",
    });

  return {
    kind: options.kind,
    offline: Boolean(options.offline),
    mock: Boolean(options.mock),
    caseId: report.case_id,
    caseTitle: report.case_title ?? null,
    generatedAt: report.generated_at,
    summary: report.executive_summary,
    overallLevel: report.overall_risk_level,
    modes: {
      ocr: report.model_status.ocr_mode,
      ner: report.model_status.ner_mode,
      discrepancy: report.model_status.discrepancy_mode,
      model: report.model_status.model_mode,
    },
    documents,
    findings,
    matches: report.verified_matches.map(toFinding),
    timeline: report.timeline.nodes
      .filter((node) => byId.has(node.doc_id))
      .sort((a, b) => a.order - b.order)
      .map((node) => ({
        docId: node.doc_id,
        title: node.title,
        docDate: node.doc_date && validDate(node.doc_date) ? node.doc_date : null,
        order: node.order,
        facts: node.facts,
      })),
  };
}

