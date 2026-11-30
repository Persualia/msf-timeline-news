/** Calendar dates as ISO strings (YYYY-MM-DD), the format of the API and of `?date=`. */

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

/** Local midnight of an ISO date; null when the string is not a real calendar date. */
export function parseIsoDate(value: string | null | undefined): Date | null {
  const match = ISO_DATE.exec(value ?? "");
  if (!match) return null;
  const [year, month, day] = match.slice(1).map(Number) as [number, number, number];
  const date = new Date(year, month - 1, day);
  // Date rolls impossible days over (31 February -> 2 March): reject them.
  return date.getFullYear() === year && date.getMonth() === month - 1 && date.getDate() === day
    ? date
    : null;
}

export function toIsoDate(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function shiftIsoDate(value: string, days: number): string {
  const date = parseIsoDate(value);
  if (!date) return value;
  date.setDate(date.getDate() + days);
  return toIsoDate(date);
}

/** Today for the site's audience, whatever the timezone of the browser. */
export function todayInMadrid(now: Date = new Date()): string {
  // en-CA formats dates as YYYY-MM-DD.
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(now);
}

const longDate = new Intl.DateTimeFormat("es-ES", { dateStyle: "long" });

export function formatLongDate(value: string): string {
  const date = parseIsoDate(value);
  return date ? longDate.format(date) : value;
}
