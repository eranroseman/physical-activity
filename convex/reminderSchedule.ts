import { Temporal } from "@js-temporal/polyfill";
import type { Doc } from "./_generated/dataModel";
import type { MutationCtx, QueryCtx } from "./_generated/server";
import { localDateAt, weekBounds, weekOf } from "./domain/calendar";
import { needsFollowUp } from "./domain/outcomes";
import type { RecordId } from "./records";
import { readWeek } from "./weekly";

export const clock = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
export const defaults = {
  weekly: { enabled: false, weekday: 7, time: "18:00" },
  daily: { enabled: false },
};

export function instant(date: Temporal.PlainDate, time: string, zone: string) {
  // Compatible disambiguation advances through gaps and picks the earlier repeated hour.
  return date.toPlainDateTime(time).toZonedDateTime(zone, { disambiguation: "compatible" }).epochMilliseconds;
}

type Identity = Pick<Doc<"reminderSlots">, "occurrenceId" | "date" | "plannedId">;
type Slot = Identity & { due: number; end: number; saved: Doc<"reminderSlots"> | null };

export async function schedule(
  ctx: QueryCtx, record: Doc<"records">, now: number, scope: "dispatch" | "coach" = "dispatch",
) {
  const { _id: recordId, timeZone, reminders } = record;
  const slots: Slot[] = [];
  let nextDue: number | undefined;
  if (!reminders || (!reminders.weekly.enabled && !reminders.daily.enabled)) return { slots, nextDue, afterDue: nextDue };
  const { weekly, daily } = reminders;
  const today = localDateAt(now, timeZone);
  const date = Temporal.PlainDate.from(today);
  const monday = date.subtract({ days: date.dayOfWeek - 1 });
  // Revisit at the ISO boundary even if this week's plan has no remaining invitations.
  nextDue = instant(monday.add({ weeks: 1 }), "00:00", timeZone);
  let afterDue = nextDue;

  // The next ISO rollover rebuilds the index. Every postponement due before
  // then ends at most a week later. The coach can also move later invitations.
  const horizon = monday.add({ weeks: 2 }).toString();
  const postponed = ctx.db.query("reminderSlots").withIndex("by_record_end", (q) => {
    const active = q.eq("recordId", recordId).gte("postponedEnd", today);
    return scope === "coach" ? active : active.lte("postponedEnd", horizon);
  });
  const weeks = new Set([weekOf(today)]);
  for await (const slot of postponed) weeks.add(weekOf(slot.date));

  async function add(identity: Identity, due: number, end: number) {
    const saved = await ctx.db.query("reminderSlots").withIndex("by_record_slot", (q) =>
      q.eq("recordId", recordId).eq("occurrenceId", identity.occurrenceId)).unique();
    if (saved?.until) {
      const [day, time] = saved.until.split("T");
      const replacement = Temporal.PlainDate.from(day);
      const postponedDue = instant(replacement, time, timeZone);
      // Postponing a daily reminder can only delay the current plan's invitation.
      due = identity.plannedId ? Math.max(due, postponedDue) : postponedDue;
      if (identity.plannedId) {
        end = instant(replacement.add({ days: 1 }), "00:00", timeZone);
      } else {
        const days = (weekly.weekday - replacement.dayOfWeek + 7) % 7;
        const next = replacement.add({ days });
        end = instant(next, weekly.time, timeZone);
        if (end <= due) end = instant(next.add({ weeks: 1 }), weekly.time, timeZone);
      }
    }
    if (end > now) slots.push({ ...identity, due, end, saved });
  }

  if (daily.enabled) {
    for (const week of weeks) {
      const { planned } = await readWeek(ctx, recordId, week, today);
      for (const item of planned) {
        const time = item.localTime ?? daily.fallbackTime;
        if (!item.date || !time || !needsFollowUp(item.outcome)) continue;
        const day = Temporal.PlainDate.from(item.date);
        await add({ occurrenceId: `daily:${item.id}:${item.date}`, date: item.date, plannedId: item.id },
          instant(day, time, timeZone), instant(day.add({ days: 1 }), "00:00", timeZone));
      }
    }
  }
  if (weekly.enabled) {
    weeks.add(weekOf(monday.subtract({ weeks: 1 }).toString()));
    for (const week of weeks) {
      if (record.firstWeeklyWeek && week < record.firstWeeklyWeek) continue;
      const review = await ctx.db.query("reviews").withIndex("by_record_week", (q) =>
        q.eq("recordId", recordId).eq("week", week)).unique();
      if (review?.complete) continue;
      const day = Temporal.PlainDate.from(weekBounds(week).start).add({ days: weekly.weekday - 1 });
      await add({ occurrenceId: `weekly:${week}`, date: day.toString() },
        instant(day, weekly.time, timeZone), instant(day.add({ weeks: 1 }), weekly.time, timeZone));
    }
  }
  for (const slot of slots) {
    if (slot.saved?.deliveryId) continue;
    nextDue = Math.min(nextDue, slot.due);
    if (slot.due > now) afterDue = Math.min(afterDue, slot.due);
  }
  return { slots, nextDue, afterDue };
}

export async function recomputeDue(ctx: MutationCtx, recordId: RecordId, now: number) {
  const record = await ctx.db.get("records", recordId);
  if (record?.state !== "active" || !record.reminders) return;
  const { nextDue } = await schedule(ctx, record, now);
  if (nextDue !== record.nextDue) await ctx.db.patch("records", recordId, { nextDue });
}
