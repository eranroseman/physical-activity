import { Temporal } from "@js-temporal/polyfill";
import { ConvexError, v } from "convex/values";
import { internal } from "./_generated/api";
import type { Doc, Id } from "./_generated/dataModel";
import { internalMutation, mutation, query, type MutationCtx, type QueryCtx } from "./_generated/server";
import { requirePilot } from "./pilot";

export type RecordId = Id<"records">;

function recordsByState(
  ctx: QueryCtx | MutationCtx,
  accountId: Id<"users">,
  state: Doc<"records">["state"],
) {
  return ctx.db.query("records").withIndex("by_account_state", (q) =>
    q.eq("accountId", accountId).eq("state", state),
  );
}

export async function requireActiveRecord(
  ctx: QueryCtx | MutationCtx,
  expectedRecordId?: RecordId,
  mismatchError: "ACTIVE_RECORD_REQUIRED" | "STALE_RECORD" = "ACTIVE_RECORD_REQUIRED",
) {
  const { accountId } = await requirePilot(ctx);
  const record = await recordsByState(ctx, accountId, "active").unique();
  if (!record || (expectedRecordId !== undefined && record._id !== expectedRecordId)) {
    throw new ConvexError(mismatchError);
  }
  return record;
}

export const current = query({
  args: {},
  returns: v.union(v.null(), v.object({ recordId: v.id("records"), timeZone: v.string() })),
  handler: async (ctx) => {
    const { accountId } = await requirePilot(ctx);
    const record = await recordsByState(ctx, accountId, "active").unique();
    return record ? { recordId: record._id, timeZone: record.timeZone } : null;
  },
});

export function validateTimeZone(timeZone: string) {
  let confirmedTimeZone: string;
  try {
    confirmedTimeZone = Temporal.Instant.fromEpochMilliseconds(0).toZonedDateTimeISO(
      timeZone.trim(),
    ).timeZoneId;
  } catch {
    throw new ConvexError("INVALID_TIME_ZONE");
  }
  if (confirmedTimeZone.startsWith("+") || confirmedTimeZone.startsWith("-")) {
    throw new ConvexError("INVALID_TIME_ZONE");
  }
  return confirmedTimeZone;
}

export const start = mutation({
  args: { timeZone: v.string() },
  returns: v.id("records"),
  handler: async (ctx, { timeZone }): Promise<RecordId> => {
    const { accountId } = await requirePilot(ctx);
    const existing = await recordsByState(ctx, accountId, "active").unique();
    if (existing) return existing._id;

    return await ctx.db.insert("records", {
      accountId,
      state: "active",
      revision: 0,
      timeZone: validateTimeZone(timeZone),
    });
  },
});

function recordChildren(ctx: MutationCtx, recordId: RecordId) {
  return [
    ctx.db.query("activities").withIndex("by_record_date", (q) => q.eq("recordId", recordId)),
    ctx.db.query("activityReceipts").withIndex(
      "by_record_submission", (q) => q.eq("recordId", recordId),
    ),
    ctx.db.query("reminderSlots").withIndex("by_record_slot", (q) => q.eq("recordId", recordId)),
    ctx.db.query("reminderDeliveries").withIndex("by_record", (q) => q.eq("recordId", recordId)),
    ctx.db.query("profiles").withIndex("by_record", (q) => q.eq("recordId", recordId)),
    ctx.db.query("reviews").withIndex("by_record_week", (q) => q.eq("recordId", recordId)),
    ctx.db.query("reflections").withIndex("by_record_date", (q) => q.eq("recordId", recordId)),
    ctx.db.query("coachTurns").withIndex("by_turn", (q) => q.eq("recordId", recordId)),
    ctx.db.query("proposals").withIndex("by_record", (q) => q.eq("recordId", recordId)),
    ctx.db.query("weeklyPlans").withIndex("by_record_week", (q) => q.eq("recordId", recordId)),
    ctx.db.query("plannedActivities").withIndex("by_record_original_week", (q) => q.eq("recordId", recordId)),
    ctx.db.query("planRevisions").withIndex("by_record_planned_version", (q) => q.eq("recordId", recordId)),
    ctx.db.query("activityLinks").withIndex("by_record_planned", (q) => q.eq("recordId", recordId)),
    ctx.db.query("weekVersions").withIndex("by_record_week", (q) => q.eq("recordId", recordId)),
  ];
}

export const previewDeletion = query({
  args: { recordId: v.id("records") },
  returns: v.object({
    recordId: v.id("records"),
    revision: v.number(),
    counts: v.record(v.string(), v.number()),
  }),
  handler: async (ctx, { recordId }) => {
    const record = await requireActiveRecord(ctx, recordId);
    return {
      recordId,
      revision: record.revision,
      counts: {
        records: 1,
        activities: record.completedActivityCount ?? 0,
        ...(record.coachingFactCount ? { coachingFacts: record.coachingFactCount } : {}),
        ...(record.proposalCount ? { proposals: record.proposalCount } : {}),
        ...(record.weeklyPlanCount ? { weeklyPlans: record.weeklyPlanCount } : {}),
        ...(record.plannedActivityCount ? { plannedActivities: record.plannedActivityCount } : {}),
      },
    };
  },
});

export const confirmDeletion = mutation({
  args: { recordId: v.id("records"), revision: v.number() },
  returns: v.union(v.literal("deleting"), v.literal("stale")),
  handler: async (ctx, { recordId, revision }): Promise<"deleting" | "stale"> => {
    const record = await requireActiveRecord(ctx, recordId);
    if (record.revision !== revision) return "stale";

    await ctx.db.patch("records", recordId, { state: "deleting" });
    await ctx.scheduler.runAfter(0, internal.records.purge, { recordId });
    return "deleting";
  },
});

export const deletionStatus = query({
  args: {},
  returns: v.union(v.null(), v.literal("deleting")),
  handler: async (ctx) => {
    const { accountId } = await requirePilot(ctx);
    const pending = await recordsByState(ctx, accountId, "deleting").first();
    return pending ? "deleting" as const : null;
  },
});

export const purge = internalMutation({
  args: { recordId: v.id("records") },
  returns: v.null(),
  handler: async (ctx, { recordId }) => {
    const record = await ctx.db.get("records", recordId);
    if (record?.state !== "deleting") return;

    // Drain one child table per transaction. Four documents of up to 1 MiB
    // leave room for the reads and deletes within Convex's 16 MiB limits.
    for (const children of recordChildren(ctx, recordId)) {
      const batch = await children.take(4);
      if (batch.length === 0) continue;
      for (const child of batch) await ctx.db.delete(child._id);
      await ctx.scheduler.runAfter(0, internal.records.purge, { recordId });
      return;
    }
    await ctx.db.delete("records", recordId);
  },
});
