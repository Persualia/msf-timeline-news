import createClient from "openapi-fetch";
import { describe, expect, it } from "vitest";

import { ApiError, fetchHealth, type HealthReport } from "./health";
import type { paths } from "./schema";

const report: HealthReport = {
  status: "ok",
  version: "1.0.0",
  checked_at: "2026-01-01T12:00:00Z",
  components: [],
};

function clientRespondingWith(status: number, body: unknown) {
  return createClient<paths>({
    baseUrl: "http://api.test",
    fetch: async () =>
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
  });
}

describe("fetchHealth", () => {
  it("returns the report when the service is healthy", async () => {
    await expect(fetchHealth({ client: clientRespondingWith(200, report) })).resolves.toEqual(
      report,
    );
  });

  it("returns the report when the service answers 503 (down)", async () => {
    const down = { ...report, status: "down" };

    await expect(fetchHealth({ client: clientRespondingWith(503, down) })).resolves.toEqual(down);
  });

  it("throws an ApiError on unexpected responses", async () => {
    await expect(
      fetchHealth({ client: clientRespondingWith(500, { detail: "boom" }) }),
    ).rejects.toBeInstanceOf(ApiError);
  });
});
