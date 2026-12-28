import { ConvexError, v } from "convex/values";
import type { Doc } from "./_generated/dataModel";
import { internalMutation, internalQuery, query, type QueryCtx } from "./_generated/server";
import { normalizeActivity, receiptValidator, saveCompleted, type ActivityReceipt } from "./activities";
import { localDateAt } from "./domain/calendar";
import { advance, findTurn, requireCurrentTurn, view, type Turn } from "./proposals";
import { requireActiveRecord } from "./records";
import { activityFields, closedState, planChange, turnFields, turnState } from "./schema";
import { readWeek } from "./weekly";

export const proposalValidator = v.object({
  id: v.id("proposals"), reason: v.string(), change: planChange, context: v.optional(v.array(v.string())),
  state: v.union(v.literal("pending"), closedState),
});
const receipts = v.array(receiptValidator);
const snapshot = v.object({ receipts, proposal: v.optional(proposalValidator) });

async function recover(ctx: QueryCtx, turn: Doc<"coachTurns">): Promise<ActivityReceipt[]> {
  return Promise.all((turn.activityIds ?? []).map(async (activityId) => {
    const row = await ctx.db.query("activityReceipts").withIndex("by_record_activity", (q) =>
      q.eq("recordId", turn.recordId).eq("activityId", activityId)).unique();
    if (!row) throw new ConvexError("MISSING_RECEIPT");
    return { activityId, status: row.status };
  }));
}

async function result(ctx: QueryCtx, turn: Doc<"coachTurns">) {
  const proposal = turn.proposalId && await ctx.db.get("proposals", turn.proposalId);
  return {
    receipts: await recover(ctx, turn),
    ...(proposal?.state === "pending" ? { proposal: view(proposal) } : {}),
  };
}

export const receipt = query({
  args: turnFields,
  returns: v.union(v.null(), v.object({ state: turnState, receipts })),
  handler: async (ctx, turn) => {
    await requireActiveRecord(ctx, turn.recordId);
    const row = await findTurn(ctx, turn);
    return row?.state ? { state: row.state, receipts: await recover(ctx, row) } : null;
  },
});

export const reserve = internalMutation({
  args: turnFields,
  returns: v.union(v.object({ today: v.string() }), v.object({ state: turnState, result: snapshot })),
  handler: async (ctx, turn) => {
    await advance(ctx, turn);
    const { current, record } = await requireCurrentTurn(ctx, turn);
    if (current.state) return { state: current.state, result: await result(ctx, current) };
    await ctx.db.patch("coachTurns", current._id, { state: "running" });
    return { today: localDateAt(Date.now(), record.timeZone) };
  },
});

export async function running(ctx: QueryCtx, turn: Turn) {
  const active = await requireCurrentTurn(ctx, turn);
  if (active.current.state !== "running") throw new ConvexError("TURN_CLOSED");
  return active;
}

export const checkAccess = internalQuery({
  args: turnFields,
  returns: v.null(),
  handler: async (ctx, turn) => { await running(ctx, turn); },
});

export const finish = internalMutation({
  args: { ...turnFields, failed: v.boolean() },
  returns: snapshot,
  handler: async (ctx, { failed, ...turn }) => {
    const { current } = await running(ctx, turn);
    await ctx.db.patch("coachTurns", current._id, { state: failed ? "failed" : "complete" });
    return result(ctx, current);
  },
});

export const week = internalQuery({
  args: { ...turnFields, week: v.string(), asOf: v.string() },
  handler: async (ctx, { week, asOf, ...turn }) => {
    await running(ctx, turn);
    const { activities, rescheduled, ...summary } = await readWeek(ctx, turn.recordId, week, asOf);
    return {
      ...summary,
      rescheduled: rescheduled.length,
      activities: activities.map(({ id, entryLabel, date, type, minutes, intensity }) =>
        ({ id, entryLabel, date, type, minutes, intensity })),
    };
  },
});

export const saveActivities = internalMutation({
  args: {
    ...turnFields,
    activities: v.array(v.object({ ...activityFields, plannedId: v.optional(v.id("plannedActivities")) })),
  },
  returns: receipts,
  handler: async (ctx, { activities, ...turn }) => {
    const { current } = await running(ctx, turn);
    if (current.activityIds) return recover(ctx, current);
    if (!activities.length) throw new ConvexError("EMPTY_REPORT");
    const saved = [];
    const batch = activities.map(({ plannedId, ...draft }) => ({ plannedId, activity: normalizeActivity(draft) }));
    for (const [index, { activity, plannedId }] of batch.entries()) {
      saved.push(await saveCompleted(ctx, turn.recordId, `coach:${current._id}:${index}`, activity, plannedId));
    }
    await ctx.db.patch("coachTurns", current._id, { activityIds: saved.map((item) => item.activityId) });
    return saved;
  },
});
