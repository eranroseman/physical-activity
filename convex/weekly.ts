import { v } from "convex/values";
import type { Doc } from "./_generated/dataModel";
import { query, type MutationCtx, type QueryCtx } from "./_generated/server";
import type { ActivityDraft, ActivityId } from "./activities";
import { validateLocalDate, weekBounds, type IsoWeek, type LocalDate } from "./domain/calendar";
import { assessOutcome, type Outcome, type PlannedDraft, type PlannedId } from "./domain/outcomes";
import { requireActiveRecord, type RecordId } from "./records";

export type CompletedActivity = ActivityDraft & { id: ActivityId; entryLabel: string; version: number };
export type WeekSummary = {
  week: IsoWeek;
  start: LocalDate;
  end: LocalDate;
  open: boolean;
  activities: CompletedActivity[];
  planned: (PlannedDraft & { id: PlannedId; outcome: Outcome })[];
  rescheduled: PlannedId[];
  counts: Record<Outcome["status"], number>;
  totalActivities: number;
  activeDays: number;
  knownMinutes: number;
  missingDurations: number;
};

export function weekVersion(ctx: QueryCtx, recordId: RecordId, week: IsoWeek) {
  return ctx.db.query("weekVersions").withIndex("by_record_week", (q) =>
    q.eq("recordId", recordId).eq("week", week),
  ).unique();
}

export async function bumpWeeks(ctx: MutationCtx, recordId: RecordId, weeks: Iterable<IsoWeek>) {
  for (const week of new Set(weeks)) {
    const row = await weekVersion(ctx, recordId, week);
    if (row) await ctx.db.patch("weekVersions", row._id, { version: row.version + 1 });
    else await ctx.db.insert("weekVersions", { recordId, week, version: 1 });
  }
}

export function plannedLink(ctx: QueryCtx, recordId: RecordId, plannedId: PlannedId) {
  return ctx.db.query("activityLinks").withIndex("by_record_planned", (q) =>
    q.eq("recordId", recordId).eq("plannedId", plannedId),
  ).unique();
}

export function completedLink(ctx: QueryCtx, recordId: RecordId, activityId: ActivityId) {
  return ctx.db.query("activityLinks").withIndex("by_record_activity", (q) =>
    q.eq("recordId", recordId).eq("activityId", activityId),
  ).unique();
}

export function entryLabel(row: Doc<"activities">) {
  return `Entry #${row.entryNumber ?? row._id}`;
}

function completedActivity(row: Doc<"activities">): CompletedActivity {
  const { _id, version, type, date, minutes, start, intensity, notes } = row;
  return { id: _id, entryLabel: entryLabel(row), version, type, date, minutes, start, intensity, notes };
}

export async function readWeek(
  ctx: QueryCtx | MutationCtx,
  recordId: RecordId,
  week: IsoWeek,
  asOf: LocalDate,
): Promise<WeekSummary> {
  const { start, end } = weekBounds(week);
  const today = validateLocalDate(asOf);
  const [completedRows, effectiveRows, originalRows] = await Promise.all([
    ctx.db.query("activities").withIndex("by_record_date", (q) =>
      q.eq("recordId", recordId).gte("date", start).lte("date", end),
    ).collect(),
    ctx.db.query("plannedActivities").withIndex("by_record_effective_week", (q) =>
      q.eq("recordId", recordId).eq("effectiveWeek", week),
    ).collect(),
    ctx.db.query("plannedActivities").withIndex("by_record_original_week", (q) =>
      q.eq("recordId", recordId).eq("originalWeek", week),
    ).collect(),
  ]);
  const activities = completedRows.map(completedActivity);
  const planned = await Promise.all(effectiveRows.filter(({ state }) => state !== "removed").map(async (row) => {
    const link = await plannedLink(ctx, recordId, row._id);
    const completed = link && await ctx.db.get("activities", link.activityId);
    const facts = completed?.recordId === recordId ? completedActivity(completed) : null;
    const outcome = assessOutcome(
      { ...row.effective, state: row.state === "skipped" ? "skipped" : "active" },
      link && { activityId: link.activityId, ...link.decision },
      facts,
    );
    return { id: row._id, ...row.effective, outcome };
  }));
  planned.sort((a, b) => (a.date ?? "").localeCompare(b.date ?? ""));
  const counts = { fulfilled: 0, partial: 0, skipped: 0, unknown: 0 };
  for (const { outcome } of planned) counts[outcome.status]++;

  return {
    week,
    start,
    end,
    open: today >= start && today <= end,
    activities,
    planned,
    rescheduled: originalRows.filter((row) => row.state !== "removed" && row.effectiveWeek !== week)
      .map((row) => row._id),
    counts,
    totalActivities: activities.length,
    activeDays: new Set(activities.map(({ date }) => date)).size,
    knownMinutes: activities.reduce((total, { minutes }) => total + (minutes ?? 0), 0),
    missingDurations: activities.filter(({ minutes }) => minutes === null).length,
  };
}

export const get = query({
  args: { week: v.string(), asOf: v.string() },
  handler: async (ctx, { week, asOf }): Promise<WeekSummary> => {
    const record = await requireActiveRecord(ctx);
    return readWeek(ctx, record._id, week, asOf);
  },
});
