import { demoResult, demoUploads } from "./demo";
import { reconcile, type Result, type Upload } from "./api";

/** Processing boundary for the UI. The backend owns OCR and record matching. */
export interface ComparisonService {
  readonly available: boolean;
  compare(uploads: Upload[], signal?: AbortSignal): Promise<Result>;
}

/** Adapter for the existing /api/reconcile multipart contract. */
export class BackendComparisonService implements ComparisonService {
  readonly available = Boolean(process.env.NEXT_PUBLIC_API_BASE_URL);

  compare(uploads: Upload[], signal?: AbortSignal) {
    return reconcile(uploads, signal);
  }
}

/** Fictional fixture is deliberately separate from real document processing. */
export class FictionalExampleService {
  getExample(): { uploads: Upload[]; result: Result } {
    return { uploads: demoUploads, result: demoResult() };
  }
}

export const comparisonService: ComparisonService =
  new BackendComparisonService();
export const fictionalExampleService = new FictionalExampleService();
