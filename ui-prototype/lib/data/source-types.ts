import type { ExampleSummary, Review, ServiceHealth, Upload } from "./contract";

/**
 * The only way the interface gets data. Presentation components depend on
 * this interface, never on fetch or fixtures, so the mock can be swapped for
 * the real backend without touching the UI.
 */
export interface DataSource {
  readonly mode: "mock" | "backend";
  /** False when the backend URL is missing (backend mode only). */
  readonly configured: boolean;
  health(signal?: AbortSignal): Promise<ServiceHealth>;
  compare(uploads: Upload[], signal?: AbortSignal): Promise<Review>;
  listExamples(signal?: AbortSignal): Promise<ExampleSummary[]>;
  getExample(id: string, signal?: AbortSignal): Promise<Review>;
}
