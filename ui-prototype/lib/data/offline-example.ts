import { normalizeReport } from "./contract";
import report from "./fixtures/offline-example.report.json";

/**
 * Fictional example that works with no backend at all.
 *
 * `fixtures/offline-example.report.json` is an unedited response recorded from
 * the real backend (`POST /api/reconcile/blocks`) for the two made-up pages in
 * `public/demo/`. It is labeled as a made-up example everywhere it appears.
 */
export function offlineExample() {
  return normalizeReport(report, { kind: "example", offline: true });
}
