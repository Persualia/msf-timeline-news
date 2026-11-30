import { useCallback, useEffect, useState } from "react";

/**
 * A value kept in the query string, so the view can be shared as a link and survives reloads.
 * `parse` receives the raw parameter (null when absent) and returns the value to use.
 */
export function useQueryState<T extends string>(
  name: string,
  parse: (raw: string | null) => T,
): [T, (value: T) => void] {
  const read = useCallback(
    () => parse(new URLSearchParams(window.location.search).get(name)),
    [name, parse],
  );
  const [value, setValue] = useState<T>(read);

  useEffect(() => {
    const onPopState = () => setValue(read());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [read]);

  const update = useCallback(
    (next: T) => {
      const url = new URL(window.location.href);
      url.searchParams.set(name, next);
      window.history.pushState(null, "", url);
      setValue(next);
    },
    [name],
  );

  return [value, update];
}
