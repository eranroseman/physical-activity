import { Temporal } from "@js-temporal/polyfill";
import { ConvexError } from "convex/values";

export type LocalDate = string;
export type IsoWeek = string;

function plainDate(date: LocalDate): Temporal.PlainDate {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new ConvexError("INVALID_DATE");
  let parsed: Temporal.PlainDate;
  try {
    parsed = Temporal.PlainDate.from(date, { overflow: "reject" });
  } catch {
    throw new ConvexError("INVALID_DATE");
  }
  // January 1–2 of year 0000 belong to a signed ISO week-year.
  if (parsed.yearOfWeek === -1) throw new ConvexError("INVALID_DATE");
  return parsed;
}

export function validateLocalDate(date: string): LocalDate {
  return plainDate(date).toString();
}

export function localDateAt(epochMs: number, timeZone: string): LocalDate {
  return validateLocalDate(Temporal.Instant.fromEpochMilliseconds(epochMs).toZonedDateTimeISO(timeZone)
    .toPlainDate().toString());
}

export function weekOf(date: LocalDate): IsoWeek {
  const { yearOfWeek, weekOfYear } = plainDate(date);
  const year = String(yearOfWeek).padStart(4, "0");
  const week = String(weekOfYear).padStart(2, "0");
  return `${year}-W${week}`;
}

export function weekBounds(week: IsoWeek): { start: LocalDate; end: LocalDate } {
  const match = /^(\d{4})-W(\d{2})$/.exec(week);
  if (!match) throw new ConvexError("INVALID_WEEK");
  const januaryFourth = plainDate(`${match[1]}-01-04`);
  const start = januaryFourth
    .subtract({ days: januaryFourth.dayOfWeek - 1 })
    .add({ weeks: Number(match[2]) - 1 });
  if (start.yearOfWeek !== Number(match[1]) || start.weekOfYear !== Number(match[2])) {
    throw new ConvexError("INVALID_WEEK");
  }
  const sunday = start.add({ days: 6 });
  return { start: start.toString(), end: sunday.year > 9999 ? "9999-12-31" : sunday.toString() };
}
