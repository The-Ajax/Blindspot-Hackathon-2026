import { test } from "node:test";
import assert from "node:assert/strict";
import { boxSchema, normalize, validDate, type ApiResponse } from "./api";
import { demoResult, demoUploads } from "./demo";
const fixture = (): ApiResponse => {
  const r = demoResult();
  return {
    documents: r.documents,
    report: {
      timeline: r.timeline,
      discrepancies: r.discrepancies,
      discrepancy_count: r.discrepancies.length,
    },
  };
};
test("demo flags two differences and treats romanized names as equivalent", () => {
  assert.deepEqual(
    demoResult().discrepancies.map((d) => d.field),
    ["DOB", "ORIGIN_STATUS"],
  );
});
test("mapping follows request position even if response order changes", () => {
  const f = fixture();
  f.documents.reverse();
  const r = normalize(f, demoUploads);
  assert.equal(r.documents[0].url, demoUploads[1].url);
  const reordered = normalize(f, [demoUploads[1], demoUploads[0]]);
  assert.equal(reordered.documents[0].url, demoUploads[0].url);
});
test("rejects unknown references, counts, invalid dates and overflow boxes", () => {
  const f = fixture();
  f.report.discrepancies[0].source_a.doc_id = "unknown";
  assert.throws(() => normalize(f, demoUploads));
  assert.equal(
    boxSchema.safeParse({ x: 0.9, y: 0, w: 0.2, h: 0.1 }).success,
    false,
  );
  assert.equal(validDate("1984-02-30"), false);
  const bad = fixture();
  bad.report.discrepancy_count = 9;
  assert.throws(() => normalize(bad, demoUploads));
});
test("null boxes, absent confidence, empty comparisons and unordered timelines work", () => {
  const f = fixture();
  f.report.discrepancies[0].source_a.bbox = null;
  f.report.timeline.reverse();
  assert.equal(normalize(f, demoUploads).timeline[0].doc_id, "doc_1");
  f.report.discrepancies = [];
  f.report.discrepancy_count = 0;
  assert.equal(normalize(f, demoUploads).discrepancies.length, 0);
});

test("rejects timeline dates that contradict the document creation date", () => {
  const f = fixture();
  f.report.timeline[0].date = "1985-01-01";
  assert.throws(() => normalize(f, demoUploads));
});
