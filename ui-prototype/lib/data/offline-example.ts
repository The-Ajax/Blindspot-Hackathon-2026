import { normalizeReport } from "./contract";
import report from "./fixtures/offline-example.report.json";

/**
 * Fictional example that works with no backend at all.
 *
 * `fixtures/offline-example.report.json` is a response recorded from the real
 * backend (`POST /api/reconcile/blocks`) for two fictional pages rendered from
 * the synthetic training set. It is labeled as a made-up example everywhere
 * it appears.
 */
export function offlineExample() {
  return normalizeReport(report, { kind: "example", offline: true });
}
