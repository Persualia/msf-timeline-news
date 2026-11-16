import { apiClient, type ApiClient } from "./client";
import type { components } from "./schema";

export type HealthReport = components["schemas"]["HealthResponse"];
export type HealthStatus = components["schemas"]["HealthStatus"];

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`Unexpected API response (HTTP ${status})`);
    this.name = "ApiError";
  }
}

/**
 * A 503 still carries a valid health report (the service is reachable but degraded),
 * so it is returned as data; only unexpected responses are errors.
 */
export async function fetchHealth({
  signal,
  client = apiClient,
}: { signal?: AbortSignal; client?: ApiClient } = {}): Promise<HealthReport> {
  const { data, error, response } = await client.GET("/api/health", { signal });
  const report = data ?? error;
  if (!report || !("status" in report)) {
    throw new ApiError(response.status);
  }
  return report;
}
