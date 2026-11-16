import { useCallback, useEffect, useState } from "react";

import { fetchHealth, type HealthReport } from "@/lib/api/health";

export type HealthState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "success"; report: HealthReport };

export function useHealth(): { state: HealthState; reload: () => void } {
  const [state, setState] = useState<HealthState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth({ signal: controller.signal })
      .then((report) => setState({ kind: "success", report }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        console.error(error);
        setState({
          kind: "error",
          message: "No hemos podido contactar con la API. Comprueba que el backend está en marcha.",
        });
      });
    return () => controller.abort();
  }, [attempt]);

  const reload = useCallback(() => {
    setState({ kind: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  return { state, reload };
}
