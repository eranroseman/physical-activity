import { recomputeDue } from "./reminderSchedule";
import { ConvexError, v, type Infer } from "convex/values";
import type { Id } from "./_generated/dataModel";
import { mutation, type MutationCtx } from "./_generated/server";
import { assessOutcome, type PlannedId } from "./domain/outcomes";
import { bumpWeeks, completedLink, plannedLink } from "./weekly";
import { validateLocalDate, weekOf } from "./domain/calendar";
import { requireActiveRecord, type RecordId } from "./records";
import { activityFields } from "./schema";

const activityValidator = v.object(activityFields);
export const receiptValidator = v.object({
  activityId: v.id("activities"),
  status: v.union(v.literal("saved"), v.literal("removed")),
});

export type ActivityId = Id<"activities">;
export type ActivityDraft = Infer<typeof activityValidator>;
export type ActivityReceipt = Infer<typeof receiptValidator>;

export function normalizeActivity(activity: ActivityDraft): ActivityDraft {
  const type = activity.type.trim();
  if (!type) throw new ConvexError("INVALID_ACTIVITY_TYPE");
  const { minutes } = activity;
  if (minutes !== null && (!Number.isSafeInteger(minutes) || minutes <= 0)) {
    throw new ConvexError("INVALID_DURATION");
  }

  return {
    type,
    date: validateLocalDate(activity.date),
    minutes,
    start: activity.start?.trim() || undefined,
    intensity: activity.intensity?.trim() || undefined,
    notes: activity.notes?.trim() || undefined,
  };
}

async function submissionDigest(activity: ActivityDraft, plannedId?: PlannedId): Promise<string> {
  const bytes = new TextEncoder().encode(JSON.stringify({ ...activity, plannedId }));
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function saveCompleted(
  ctx: MutationCtx,
  recordId: RecordId,
  submissionId: string,
  activity: ActivityDraft,
  plannedId?: PlannedId,
): Promise<ActivityReceipt> {
  const record = await requireActiveRecord(ctx, recordId, "STALE_RECORD");
  if (!submissionId.trim()) throw new ConvexError("INVALID_SUBMISSION_ID");
  const receipt = await ctx.db.query("activityReceipts").withIndex(
    "by_record_submission", (q) => q.eq("recordId", recordId).eq("submissionId", submissionId),
  ).unique();
  if (receipt?.status === "removed") return { activityId: receipt.activityId, status: "removed" };

  const normalized = normalizeActivity(activity);
  const digest = await submissionDigest(normalized, plannedId);
  if (receipt) {
    if (receipt.digest !== digest) throw new ConvexError("SUBMISSION_MISMATCH");
    return { activityId: receipt.activityId, status: "saved" };
  }

  // The creation revision is unique within this record, even after corrections and removals.
  const entryNumber = record.revision + 1;
  const activityId = await ctx.db.insert("activities", { recordId, entryNumber, version: 1, ...normalized });
  const weeks = [weekOf(normalized.date)];
  if (plannedId) {
    const planned = await ctx.db.get("plannedActivities", plannedId);
    if (planned?.recordId !== recordId) throw new ConvexError("INVALID_PLANNED_ACTIVITY");
    const decision = { basis: "attempt" } as const;
    const outcome = assessOutcome(planned.effective, { activityId, ...decision }, { id: activityId, ...normalized });
    if (planned.state === "active" && outcome.reason !== "incompatible_link" &&
      !await plannedLink(ctx, recordId, plannedId)) {
      await ctx.db.insert("activityLinks", { recordId, plannedId, activityId, decision });
      weeks.push(planned.originalWeek, planned.effectiveWeek);
    }
  }
  await bumpWeeks(ctx, recordId, weeks);
  await ctx.db.insert("activityReceipts", { recordId, submissionId, activityId, status: "saved", digest });
  await ctx.db.patch("records", recordId, {
    revision: record.revision + 1,
    completedActivityCount: (record.completedActivityCount ?? 0) + 1,
  });
  if (plannedId) await recomputeDue(ctx, recordId, Date.now());
  return { activityId, status: "saved" };
}

export const log = mutation({
  args: {
    recordId: v.id("records"), submissionId: v.string(), activity: activityValidator,
    plannedId: v.optional(v.id("plannedActivities")),
  },
  returns: receiptValidator,
  handler: (ctx, { recordId, submissionId, activity, plannedId }) =>
    saveCompleted(ctx, recordId, submissionId, activity, plannedId),
});

async function requireActivity(
  ctx: MutationCtx,
  recordId: RecordId,
  activityId: ActivityId,
  expectedVersion: number,
) {
  const record = await requireActiveRecord(ctx, recordId, "STALE_RECORD");
  const activity = await ctx.db.get("activities", activityId);
  if (!activity || activity.recordId !== recordId || activity.version !== expectedVersion) {
    throw new ConvexError("STALE_ACTIVITY");
  }
  return { record, activity };
}

async function activityChanged(
  ctx: MutationCtx, recordId: RecordId, activityId: ActivityId, oldDate: string, newDate?: string,
) {
  const weeks = [weekOf(oldDate)];
  if (newDate) weeks.push(weekOf(newDate));
  const link = await completedLink(ctx, recordId, activityId);
  if (link) {
    const planned = await ctx.db.get("plannedActivities", link.plannedId);
    if (planned?.recordId !== recordId) throw new ConvexError("INVALID_PLANNED_ACTIVITY");
    weeks.push(planned.originalWeek, planned.effectiveWeek);
    if (!newDate) await ctx.db.delete("activityLinks", link._id);
  }
  await bumpWeeks(ctx, recordId, weeks);
}

const changeArgs = {
  recordId: v.id("records"),
  activityId: v.id("activities"),
  expectedVersion: v.number(),
};

export const correct = mutation({
  args: { ...changeArgs, activity: activityValidator },
  returns: v.object({ activityId: v.id("activities"), version: v.number() }),
  handler: async (ctx, { recordId, activityId, expectedVersion, activity }) => {
    const current = await requireActivity(ctx, recordId, activityId, expectedVersion);
    const normalized = normalizeActivity(activity);
    const fields = Object.keys(activityFields) as Array<keyof ActivityDraft>;
    if (fields.every((field) => current.activity[field] === normalized[field])) {
      return { activityId, version: expectedVersion };
    }

    if (fields.some((field) => field !== "notes" && current.activity[field] !== normalized[field])) {
      await activityChanged(ctx, recordId, activityId, current.activity.date, normalized.date);
    }
    const version = expectedVersion + 1;
    await ctx.db.patch("activities", activityId, { ...normalized, version });
    await ctx.db.patch("records", recordId, { revision: current.record.revision + 1 });
    await recomputeDue(ctx, recordId, Date.now());
    return { activityId, version };
  },
});

export const remove = mutation({
  args: changeArgs,
  returns: receiptValidator,
  handler: async (ctx, { recordId, activityId, expectedVersion }): Promise<ActivityReceipt> => {
    const { record, activity } = await requireActivity(ctx, recordId, activityId, expectedVersion);
    const receipt = await ctx.db.query("activityReceipts").withIndex(
      "by_record_activity", (q) => q.eq("recordId", recordId).eq("activityId", activityId),
    ).unique();
    if (!receipt) throw new ConvexError("ACTIVITY_RECEIPT_REQUIRED");

    await activityChanged(ctx, recordId, activityId, activity.date);
    await ctx.db.delete("activities", activityId);
    await ctx.db.patch("activityReceipts", receipt._id, { status: "removed", digest: undefined });
    await ctx.db.patch("records", recordId, {
      revision: record.revision + 1,
      completedActivityCount: (record.completedActivityCount ?? 0) - 1,
    });
    await recomputeDue(ctx, recordId, Date.now());
    return { activityId, status: "removed" };
  },
});
