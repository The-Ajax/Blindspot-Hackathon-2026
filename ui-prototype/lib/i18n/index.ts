import { en, type Messages } from "./en";

/**
 * Active interface messages. English only for now; add `ko.ts` satisfying
 * `Messages` and choose it here (for example from a user setting) later.
 */
export const t: Messages = en;
export type { Messages };

const dateFormatter = new Intl.DateTimeFormat(en.locale, {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** Formats YYYY-MM-DD with the month as a word, so day/month cannot be confused. */
export function formatDate(value: string | null | undefined) {
  if (!value) return null;
  const date = new Date(`${value.slice(0, 10)}T00:00:00Z`);
  return Number.isNaN(date.getTime()) ? value : dateFormatter.format(date);
}
