import { Temporal } from "@js-temporal/polyfill";
import { ConvexError, v, type Infer } from "convex/values";
import { internal } from "./_generated/api";
import { env, internalMutation, internalQuery, mutation, query } from "./_generated/server";
import { running } from "./coachTurns";
import { localDateAt, weekOf } from "./domain/calendar";
import { getPilotForUser } from "./pilot";
import { requireActiveRecord, validateTimeZone } from "./records";
import { message } from "./reminderDelivery";
import { clock, defaults, instant, recomputeDue, schedule } from "./reminderSchedule";
import { mailRequest, reminderFields, turnFields } from "./schema";

const settings = { recordId: v.id("records"), timeZone: v.string(), ...reminderFields };
const preferencesValidator = v.object(settings);
export type ReminderPreferences = Infer<typeof preferencesValidator>;

export const preferences = query({
  args: {},
  returns: preferencesValidator,
  handler: async (ctx): Promise<ReminderPreferences> => {
    const record = await requireActiveRecord(ctx);
    return { recordId: record._id, timeZone: record.timeZone, ...(record.reminders ?? defaults) };
  },
});

export const update = mutation({
  args: settings,
  returns: preferencesValidator,
  handler: async (ctx, { recordId, timeZone, weekly, daily }): Promise<ReminderPreferences> => {
    const record = await requireActiveRecord(ctx, recordId);
    timeZone = validateTimeZone(timeZone);
    if (!Number.isInteger(weekly.weekday) || weekly.weekday < 1 || weekly.weekday > 7 ||
        !clock.test(weekly.time) || (daily.fallbackTime !== undefined && !clock.test(daily.fallbackTime))) {
      throw new ConvexError("INVALID_SCHEDULE");
    }
    const now = Date.now();
    await ctx.db.patch("records", recordId, {
      reminders: { weekly, daily }, timeZone, revision: record.revision + 1,
      firstWeeklyWeek: weekly.enabled && !record.reminders?.weekly.enabled
        ? weekOf(localDateAt(now, timeZone)) : record.firstWeeklyWeek,
    });
    await recomputeDue(ctx, recordId, now);
    return { recordId, timeZone, weekly, daily };
  },
});

export const eligible = internalQuery({
  args: turnFields,
  returns: v.array(v.object({ occurrenceId: v.string(), localTime: v.string(), timeZone: v.string() })),
  handler: async (ctx, turn) => {
    const { record } = await running(ctx, turn);
    const { slots } = await schedule(ctx, record, Date.now(), "coach");
    return slots.filter((slot) => !slot.saved?.deliveryId).map(({ occurrenceId, due }) => ({
      occurrenceId, timeZone: record.timeZone,
      localTime: Temporal.Instant.fromEpochMilliseconds(due).toZonedDateTimeISO(record.timeZone)
        .toPlainDateTime().toString({ smallestUnit: "minute" }),
    }));
  },
});

export const postpone = internalMutation({
  args: { ...turnFields, occurrenceId: v.string(), until: v.string() },
  returns: v.null(),
  handler: async (ctx, { occurrenceId, until, ...turn }) => {
    const { record } = await running(ctx, turn);
    const now = Date.now();
    const { slots } = await schedule(ctx, record, now, "coach");
    const slot = slots.find((s) => s.occurrenceId === occurrenceId);
    if (!slot || slot.saved?.deliveryId || !/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(until)) {
      throw new ConvexError("INVALID_POSTPONEMENT");
    }
    const [day, time] = until.split("T");
    const date = Temporal.PlainDate.from(day);
    if (!clock.test(time) || instant(date, time, record.timeZone) <= Math.max(now, slot.due)) {
      throw new ConvexError("INVALID_POSTPONEMENT");
    }
    // Index a conservative local date. Schedule resolves the exact expiry from current preferences.
    const postponedEnd = slot.plannedId ? day : date.add({ weeks: 1 }).toString();
    if (slot.saved) await ctx.db.patch("reminderSlots", slot.saved._id, { until, postponedEnd });
    else await ctx.db.insert("reminderSlots", {
      recordId: record._id, occurrenceId, date: slot.date, plannedId: slot.plannedId, until, postponedEnd,
    });
    await ctx.db.patch("records", record._id, { revision: record.revision + 1 });
    await recomputeDue(ctx, record._id, now);
  },
});

const minute = 60_000;
const deliveryId = v.id("reminderDeliveries");

// Claim by leasing the indexed wake-up. A lost scheduled action becomes claimable again.
export const dispatchDue = internalMutation({
  args: { now: v.optional(v.number()) },
  returns: v.null(),
  handler: async (ctx, { now = Date.now() }): Promise<void> => {
    const due = await ctx.db.query("records").withIndex("by_due", (q) =>
      q.eq("state", "active").gt("nextDue", undefined).lte("nextDue", now)).take(32);
    for (const record of due) {
      await ctx.db.patch("records", record._id, { nextDue: now + 5 * minute });
      await ctx.scheduler.runAfter(0, internal.reminderDelivery.deliver, { recordId: record._id });
    }
    const retries = await ctx.db.query("reminderDeliveries").withIndex("by_retry", (q) =>
      q.gt("retryAt", undefined).lte("retryAt", now)).take(32);
    for (const row of retries) {
      await ctx.db.patch("reminderDeliveries", row._id, { retryAt: now + 5 * minute, queued: true });
      await ctx.scheduler.runAfter(0, internal.reminderDelivery.deliver, {
        recordId: row.recordId, deliveryId: row._id,
      });
    }
  },
});

const pending = v.object({ deliveryId, request: mailRequest, deadline: v.number() });
const uncertain = { status: "uncertain", retryAt: undefined, queued: undefined, request: undefined } as const;

export const prepare = internalMutation({
  args: { recordId: v.id("records"), deliveryId: v.optional(deliveryId) },
  returns: v.union(pending, v.null()),
  handler: async (ctx, { recordId, deliveryId }): Promise<Infer<typeof pending> | null> => {
    const now = Date.now();
    const record = await ctx.db.get("records", recordId);
    if (record?.state !== "active") return null;
    const pilot = await getPilotForUser(ctx, record.accountId);
    const { slots, afterDue } = await schedule(ctx, record, now);
    const due = slots.filter((slot) => slot.due <= now);
    if (deliveryId) {
      const row = await ctx.db.get("reminderDeliveries", deliveryId);
      if (row?.recordId !== recordId || !row.queued || row.status !== "pending") return null;
      if (!pilot || !row.request || row.request.to !== pilot.verifiedEmail || now >= row.deadline ||
          !row.slots.every((id) => due.some((s) => s.occurrenceId === id && s.saved?.deliveryId === deliveryId))) {
        await ctx.db.patch("reminderDeliveries", deliveryId, uncertain);
        return null;
      }
      await ctx.db.patch("reminderDeliveries", deliveryId, {
        queued: undefined, attempts: row.attempts + 1,
        retryAt: Math.min(row.deadline, now + minute * Math.min(60, 5 * 2 ** row.attempts)),
      });
      return env.RESEND_API_KEY ? { deliveryId, request: row.request, deadline: row.deadline } : null;
    }

    const fresh = due.filter((slot) => !slot.saved?.deliveryId);
    await ctx.db.patch("records", recordId, { nextDue: pilot ? afterDue : now + 60 * minute });
    if (!pilot || !fresh.length) return null;

    // Reserve the exact subset together with its immutable wire request before any I/O.
    const deadline = Math.min(now + (24 * 60 - 1) * minute, ...fresh.map((s) => s.end));
    const id = await ctx.db.insert("reminderDeliveries", {
      recordId, slots: fresh.map((s) => s.occurrenceId), status: "failed", attempts: 0, deadline,
    });
    for (const { occurrenceId, date, plannedId, saved } of fresh) {
      if (saved) await ctx.db.patch("reminderSlots", saved._id, { deliveryId: id });
      else await ctx.db.insert("reminderSlots", { recordId, occurrenceId, date, plannedId, deliveryId: id });
    }
    if (!env.RESEND_API_KEY || !env.SITE_URL || !env.REMINDER_FROM) return null;
    const request = message({ to: pilot.verifiedEmail, occurrenceKey: id, appUrl: env.SITE_URL }, env.REMINDER_FROM);
    await ctx.db.patch("reminderDeliveries", id, {
      request, attempts: 1, status: "pending", retryAt: Math.min(deadline, now + 5 * minute),
    });
    return { deliveryId: id, request, deadline };
  },
});

export const accept = internalMutation({
  args: { deliveryId, providerId: v.string() },
  returns: v.null(),
  handler: async (ctx, { deliveryId, providerId }) => {
    const row = await ctx.db.get("reminderDeliveries", deliveryId);
    if (!row || (row.status !== "pending" && row.status !== "uncertain")) return;
    const record = await ctx.db.get("records", row.recordId);
    if (record?.state !== "active") return;
    await ctx.db.patch("reminderDeliveries", deliveryId, {
      status: "sent", providerId, retryAt: undefined, queued: undefined, request: undefined,
    });
  },
});
