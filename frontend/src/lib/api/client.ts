import createClient from "openapi-fetch";

import type { paths } from "./schema";

export type ApiClient = ReturnType<typeof createClient<paths>>;

// Relative base URL: the API is always reached through the same origin (/api is proxied).
export const apiClient: ApiClient = createClient<paths>({ baseUrl: "" });
