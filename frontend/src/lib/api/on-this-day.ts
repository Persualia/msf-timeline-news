import { apiClient, type ApiClient } from "./client";
import { ApiError } from "./health";
import type { components } from "./schema";

export type Edition = components["schemas"]["OnThisDayResponse"];
export type EditionStory = components["schemas"]["OnThisDayStoryResponse"];
export type Paper = components["schemas"]["Paper"];

export async function fetchEdition(
  date: string,
  { signal, client = apiClient }: { signal?: AbortSignal; client?: ApiClient } = {},
): Promise<Edition> {
  const { data, response } = await client.GET("/api/on-this-day", {
    params: { query: { date } },
    signal,
  });
  if (!data) throw new ApiError(response.status);
  return data;
}

/** URL of the front page of `date` as a self-contained HTML document. */
export function paperUrl(date: string, paper: Paper): string {
  return `/api/on-this-day/paper?${new URLSearchParams({ date, paper })}`;
}
