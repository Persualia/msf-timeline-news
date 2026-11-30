import { useCallback, useEffect, useState } from "react";

import { fetchEdition, type Edition } from "@/lib/api/on-this-day";

export type EditionState =
  { kind: "loading" } | { kind: "error"; message: string } | { kind: "success"; edition: Edition };

type Settled = Exclude<EditionState, { kind: "loading" }> & { request: string };

export function useEdition(date: string): { state: EditionState; reload: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [settled, setSettled] = useState<Settled | null>(null);
  // A result only counts for the request that produced it: anything else is still loading.
  const request = `${date}#${attempt}`;

  useEffect(() => {
    const controller = new AbortController();
    fetchEdition(date, { signal: controller.signal })
      .then((edition) => setSettled({ kind: "success", edition, request }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        console.error(error);
        setSettled({
          kind: "error",
          message:
            "No hemos podido componer la edición de este día. Comprueba que el backend está en marcha y vuelve a intentarlo.",
          request,
        });
      });
    return () => controller.abort();
  }, [date, request]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  return { state: settled?.request === request ? settled : { kind: "loading" }, reload };
}
