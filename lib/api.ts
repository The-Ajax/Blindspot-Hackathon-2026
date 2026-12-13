import { z } from "zod";
export const boxSchema = z
  .object({
    x: z.number().min(0).max(1),
    y: z.number().min(0).max(1),
    w: z.number().positive().max(1),
    h: z.number().positive().max(1),
  })
  .refine((b) => b.x + b.w <= 1.001 && b.y + b.h <= 1.001);
export type Box = z.infer<typeof boxSchema>;
const confidence = z.number().min(0).max(1).optional();
const entity = z.object({
  value: z.string(),
  confidence,
  bbox: boxSchema.nullish(),
});
const source = entity.extend({ doc_id: z.string() });
const documentSchema = z.object({
  doc_id: z.string(),
  title: z.string(),
  doc_date: z.string(),
  entities: z.record(z.string(), entity),
  ocr_blocks: z.array(
    z.object({
      block_id: z.number(),
      text: z.string(),
      confidence,
      bbox: boxSchema.nullish(),
    }),
  ),
});
export const responseSchema = z.object({
  documents: z.array(documentSchema),
  report: z.object({
    timeline: z.array(
      z.object({ doc_id: z.string(), title: z.string(), date: z.string() }),
    ),
    discrepancy_count: z.number().int().nonnegative(),
    discrepancies: z.array(
      z.object({
        field: z.string(),
        severity: z.string().optional(),
        category: z.string(),
        explanation: z.string(),
        source_a: source,
        source_b: source,
      }),
    ),
    risk_level: z.string().optional(),
  }),
  privacy_notice: z.string().optional(),
});
export type ApiResponse = z.infer<typeof responseSchema>;
export type Upload = {
  id: string;
  file?: File;
  url: string;
  title: string;
  date: string;
  filename: string;
};
export type Result = {
  documents: (z.infer<typeof documentSchema> & { url: string })[];
  discrepancies: ApiResponse["report"]["discrepancies"];
  timeline: ApiResponse["report"]["timeline"];
  demo: boolean;
};
export const fields: Record<string, string> = {
  CHILD_NAME: "Child’s name",
  DOB: "Birth date",
  LOCATION: "Birthplace",
  PARENT_NAME: "Parent’s name",
  ORIGIN_STATUS: "Family background",
};
export function category(code: string) {
  return (
    (
      {
        DOB_ALTERATION: "Birth-date difference",
        CLERICAL_DATE_TYPO: "Birth-date difference",
        IDENTITY_MISMATCH: "Name difference",
        POTENTIAL_ORPHAN_CREATION: "Family-background difference",
        TEXT_NEEDS_CHECKING: "Text needs checking",
      } as Record<string, string>
    )[code] ?? "Different information"
  );
}
export function validDate(s: string) {
  return (
    /^\d{4}-\d{2}-\d{2}$/.test(s) &&
    !Number.isNaN(Date.parse(s)) &&
    new Date(s).toISOString().slice(0, 10) === s
  );
}
export function normalize(
  raw: unknown,
  uploads: Upload[],
  demo = false,
): Result {
  const data = responseSchema.parse(raw);
  const ids = new Set(data.documents.map((d) => d.doc_id));
  if (
    ids.size !== uploads.length ||
    data.documents.length !== uploads.length ||
    data.report.discrepancy_count !== data.report.discrepancies.length
  )
    throw new Error(
      "The API returned inconsistent document or discrepancy counts.",
    );
  const documents = data.documents.map((d) => {
    const index = /^doc_([1-9]\d*)$/.exec(d.doc_id);
    const upload = index ? uploads[Number(index[1]) - 1] : undefined;
    if (!upload || !validDate(d.doc_date))
      throw new Error("The API returned an unknown document or invalid date.");
    return { ...d, url: upload.url };
  });
  if (
    data.report.discrepancies.some(
      (d) => !ids.has(d.source_a.doc_id) || !ids.has(d.source_b.doc_id),
    ) ||
    data.report.timeline.length !== documents.length ||
    new Set(data.report.timeline.map((t) => t.doc_id)).size !==
      documents.length ||
    data.report.timeline.some(
      (t) =>
        !ids.has(t.doc_id) ||
        !validDate(t.date) ||
        documents.find((d) => d.doc_id === t.doc_id)?.doc_date !== t.date,
    )
  )
    throw new Error("The API returned invalid source references or timeline.");
  return {
    documents,
    discrepancies: data.report.discrepancies,
    timeline: [...data.report.timeline].sort((a, b) =>
      a.date.localeCompare(b.date),
    ),
    demo,
  };
}
export async function reconcile(uploads: Upload[], signal?: AbortSignal) {
  if (uploads.some((u) => !u.date))
    throw new Error(
      "The connected comparison service currently needs an issue date for each document. Your dates are still optional here; leave one blank if you are unsure, and ask your service team to enable unknown dates before comparing.",
    );
  const body = new FormData();
  for (const u of uploads) {
    if (!u.file) throw new Error("An original image is missing.");
    body.append("files", u.file);
  }
  body.append(
    "metadata",
    JSON.stringify(uploads.map((u) => ({ title: u.title, doc_date: u.date }))),
  );
  const base = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (!base)
    throw new Error(
      "Configure NEXT_PUBLIC_API_BASE_URL to connect to your backend. You can also try the synthetic demo.",
    );
  const res = await fetch(`${base.replace(/\/$/, "")}/api/reconcile`, {
    method: "POST",
    body,
    signal,
  });
  if (!res.ok)
    throw new Error(`Analysis failed (HTTP ${res.status}). Please retry.`);
  try {
    return normalize(await res.json(), uploads);
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error(
      "The backend returned an invalid response. Your documents are still available; please retry or contact the API team.",
    );
  }
}
