import { backendSource } from "./backend-source";
import { mockSource } from "./mock-source";
import { offlineExample } from "./offline-example";
import type { DataSource } from "./source-types";

export type { DataSource } from "./source-types";

/**
 * Data source selection. The prototype uses recorded MOCK data by default.
 * Set NEXT_PUBLIC_RECORDDIFF_DATA=backend and NEXT_PUBLIC_API_BASE_URL to use
 * the real backend instead (no interface changes needed).
 */
export const comparisonService: DataSource =
  process.env.NEXT_PUBLIC_RECORDDIFF_DATA === "backend" ? backendSource : mockSource;

export const offlineExampleService = { get: offlineExample };
