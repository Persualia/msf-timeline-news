import createClient from "openapi-fetch";
import { describe, expect, it } from "vitest";

import { ApiError } from "./health";
import { fetchEdition, paperUrl, type Edition } from "./on-this-day";
import type { paths } from "./schema";

const edition: Edition = {
  date: "2026-11-20",
  total: 0,
  years: [],
  template: "empty",
  pages: 1,
  stories: [],
};

function clientRespondingWith(status: number, body: unknown, requests: string[] = []) {
  return createClient<paths>({
    baseUrl: "http://api.test",
    fetch: async (request) => {
      requests.push(request.url);
      return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    },
  });
}

describe("fetchEdition", () => {
  it("asks for the edition of the given date", async () => {
    const requests: string[] = [];

    const result = await fetchEdition("2026-11-20", {
      client: clientRespondingWith(200, edition, requests),
    });

    expect(result).toEqual(edition);
    expect(requests).toEqual(["http://api.test/api/on-this-day?date=2026-11-20"]);
  });

  it("throws an ApiError when the API fails", async () => {
    await expect(
      fetchEdition("2026-11-20", { client: clientRespondingWith(500, { detail: "boom" }) }),
    ).rejects.toBeInstanceOf(ApiError);
  });
});

describe("paperUrl", () => {
  it("points at the HTML front page of the date and paper", () => {
    expect(paperUrl("2026-11-20", "white")).toBe(
      "/api/on-this-day/paper?date=2026-11-20&paper=white",
    );
  });
});
