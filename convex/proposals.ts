import { recomputeDue } from "./reminderSchedule";
import { ConvexError, convexToJson, v, type Infer } from "convex/values";
import type { Doc, Id } from "./_generated/dataModel";
import { internalMutation, mutation, type MutationCtx, type QueryCtx } from "./_generated/server";
import { weekBounds, weekOf } from "./domain/calendar";
import { assessOutcome, substitutionFingerprint, validatePlannedDraft } from "./domain/outcomes";
import { requireActiveRecord, type RecordId } from "./records";
import { closedState, planChange, turnFields } from "./schema";
import { bumpWeeks, completedLink, entryLabel, plannedLink, weekVersion } from "./weekly";

export type PlanChange = Infer<typeof planChange>;
const turnValidator = v.object(turnFields);
export type Turn = Infer<typeof turnValidator>;

type Proposal = Doc<"proposals">;
export type ProposalView = Pick<Proposal, "reason" | "change" | "state"> & {
  id: Proposal["_id"];
  context?: string[];
};
export type ProposalReceipt = { proposalId: Proposal["_id"]; state: Infer<typeof closedState> };

export function findTurn(ctx: QueryCtx, { recordId, conversationId, turnId }: Turn) {
  return ctx.db.query("coachTurns").withIndex("by_turn", (q) =>
    q.eq("recordId", recordId).eq("conversationId", conversationId).eq("turnId", turnId),
  ).unique();
}

export async function requireCurrentTurn(ctx: QueryCtx, turn: Turn) {
  const record = await requireActiveRecord(ctx, turn.recordId);
  const current = await findTurn(ctx, turn);
  if (!current?.current) throw new ConvexError("STALE_TURN");
  return { record, current };
}

export async function advance(ctx: MutationCtx, turn: Turn) {
  const { recordId, conversationId, turnId } = turn;
  const record = await requireActiveRecord(ctx, recordId);
  if (!conversationId.trim() || !turnId.trim()) throw new ConvexError("INVALID_TURN");
  const seen = await findTurn(ctx, turn);
  if (seen?.current) return;
  if (seen) throw new ConvexError("STALE_TURN");

  const previous = await ctx.db.query("coachTurns").withIndex("by_current", (q) =>
    q.eq("recordId", recordId).eq("conversationId", conversationId).eq("current", true),
  ).unique();
  if (previous) {
    await ctx.db.patch("coachTurns", previous._id, {
      current: false, state: previous.state === "running" ? "failed" : previous.state,
    });
    const proposal = previous.proposalId && await ctx.db.get("proposals", previous.proposalId);
    if (proposal?.state === "pending") {
      await ctx.db.patch("proposals", proposal._id, { state: "retired" });
      await ctx.db.patch("records", recordId, { revision: record.revision + 1 });
    }
  }
  await ctx.db.insert("coachTurns", { recordId, conversationId, turnId, current: true });
}

export const advanceTurn = internalMutation({ args: turnFields, handler: advance });

async function requireCompleted(ctx: QueryCtx, recordId: RecordId, id: Id<"activities">) {
  const activity = await ctx.db.get("activities", id);
  if (activity?.recordId !== recordId) throw new ConvexError("INVALID_ACTIVITY");
  return activity;
}

function describe(activity: Doc<"activities">) {
  const { type, date, start, intensity, minutes } = activity;
  return [entryLabel(activity), date, start, type, intensity, minutes === null ? "duration unknown" : minutes + " min"]
    .filter(Boolean).join(" · ");
}

// Resolve all dependencies in one place for both review and confirmation.
// Only a successful confirmation invokes the returned write.
async function prepare(ctx: MutationCtx, record: Doc<"records">, change: PlanChange) {
  const recordId = record._id;
  const context: string[] = [];
  const weeks = new Set<string>();
  if (change.kind === "createWeek" || change.kind === "addActivity") {
    const { week } = change;
    weekBounds(week);
    weeks.add(week);
    const existing = await ctx.db.query("weeklyPlans").withIndex("by_record_week", (q) =>
      q.eq("recordId", recordId).eq("week", week),
    ).unique();
    if (change.kind === "createWeek" && existing) throw new ConvexError("PLAN_EXISTS");
    if (change.kind === "addActivity" && !existing) throw new ConvexError("PLAN_REQUIRED");
    const activities = change.kind === "createWeek" ? change.activities : [change.activity];
    for (const activity of activities) {
      validatePlannedDraft(activity);
      if (activity.date !== null && weekOf(activity.date) !== week) throw new ConvexError("WRONG_WEEK");
    }
    return { context, weeks, apply: async () => {
      const planId = existing?._id ?? await ctx.db.insert("weeklyPlans", { recordId, week });
      for (const activity of activities) {
        await ctx.db.insert("plannedActivities", {
          recordId, planId, original: activity, originalWeek: week, effective: activity, effectiveWeek: week,
          state: "active", version: 1,
        });
      }
      await ctx.db.patch("records", recordId, {
        weeklyPlanCount: (record.weeklyPlanCount ?? 0) + (existing ? 0 : 1),
        plannedActivityCount: (record.plannedActivityCount ?? 0) + activities.length,
      });
    } };
  }

  const { plannedId } = change;
  const planned = await ctx.db.get("plannedActivities", plannedId);
  if (planned?.recordId !== recordId || planned.state === "removed") {
    throw new ConvexError("INVALID_PLANNED_ACTIVITY");
  }
  weeks.add(planned.originalWeek).add(planned.effectiveWeek);
  const { type, date, minutes, intensity, localTime, schedule, fallback } = planned.effective;
  context.push(["Planned", date ?? planned.effectiveWeek, localTime, type, minutes + " min", intensity, schedule,
    fallback && `If ${fallback.condition}, ${fallback.type} for ${fallback.minutes} min`,
    planned.state === "skipped" && "skipped"].filter(Boolean).join(" · "));
  const prior = await plannedLink(ctx, recordId, plannedId);
  if (prior) {
    const previous = await requireCompleted(ctx, recordId, prior.activityId);
    weeks.add(weekOf(previous.date));
    context.push("Currently linked to " + describe(previous));
  }

  if (change.kind === "linkActivity") {
    const { activityId, basis, condition } = change;
    if (planned.state !== "active") throw new ConvexError("SKIPPED_ACTIVITY");
    const activity = await requireCompleted(ctx, recordId, activityId);
    const claimed = await completedLink(ctx, recordId, activityId);
    if (claimed && claimed.plannedId !== plannedId) throw new ConvexError("ACTIVITY_ALREADY_LINKED");
    weeks.add(weekOf(activity.date));
    context.push("Completed · " + describe(activity));
    const facts = { ...activity, id: activityId };
    let decision: Doc<"activityLinks">["decision"];
    if (basis === "fallback") {
      if (!fallback || condition !== fallback.condition ||
        activity.type.trim().toLowerCase() !== fallback.type.trim().toLowerCase()) {
        throw new ConvexError("INVALID_FALLBACK");
      }
      decision = { basis, condition };
    } else {
      if (condition !== undefined) throw new ConvexError("UNEXPECTED_CONDITION");
      decision = basis === "attempt" ? { basis } : { basis, fingerprint: substitutionFingerprint(facts) };
    }
    const outcome = assessOutcome(planned.effective, { ...decision, activityId }, facts);
    if (outcome.reason === "incompatible_link") throw new ConvexError("INCOMPATIBLE_LINK");
    return { context, weeks, apply: async () => {
      if (prior) await ctx.db.delete("activityLinks", prior._id);
      await ctx.db.insert("activityLinks", { recordId, plannedId, activityId, decision });
    } };
  }

  const patch = change.kind === "reviseActivity" ? change.patch : {};
  if (change.kind === "reviseActivity" && !Object.keys(patch).length) throw new ConvexError("EMPTY_REVISION");
  const effective = validatePlannedDraft({ ...planned.effective, ...patch });
  const effectiveWeek = effective.date === null ? planned.effectiveWeek : weekOf(effective.date);
  weeks.add(effectiveWeek);
  const state: Doc<"plannedActivities">["state"] = change.kind === "skipActivity" ? "skipped" :
    change.kind === "removePlannedActivity" ? "removed" : planned.state;
  const revision = { version: planned.version + 1, effective, effectiveWeek, state };
  return { context, weeks, apply: async () => {
    if (prior && state !== "active") await ctx.db.delete("activityLinks", prior._id);
    await ctx.db.patch("plannedActivities", plannedId, revision);
    await ctx.db.insert("planRevisions", { recordId, plannedId, ...revision });
    if (state === "removed") {
      await ctx.db.patch("records", recordId, { plannedActivityCount: (record.plannedActivityCount ?? 1) - 1 });
    }
  } };
}

export function view({ _id, reason, context, change, state }: Proposal): ProposalView {
  return { id: _id, reason, context, change, state };
}

export const offer = internalMutation({
  args: { ...turnFields, reason: v.string(), change: planChange },
  handler: async (ctx, { reason, change, ...turn }): Promise<ProposalView> => {
    const { record, current } = await requireCurrentTurn(ctx, turn);
    if (current.state && current.state !== "running") throw new ConvexError("TURN_CLOSED");
    if (!reason.trim()) throw new ConvexError("REASON_REQUIRED");
    if (current.proposalId) {
      const previous = await ctx.db.get("proposals", current.proposalId);
      if (!previous || previous.reason !== reason ||
        JSON.stringify(convexToJson(previous.change)) !== JSON.stringify(convexToJson(change))) {
        throw new ConvexError("TURN_ALREADY_OFFERED");
      }
      return view(previous);
    }
    const { context, weeks } = await prepare(ctx, record, change);
    const versions = await Promise.all([...weeks].map(async (week) => ({
      week, version: (await weekVersion(ctx, record._id, week))?.version ?? 0,
    })));
    const id = await ctx.db.insert("proposals", { ...turn, reason, context, change, versions, state: "pending" });
    await ctx.db.patch("coachTurns", current._id, { proposalId: id });
    await ctx.db.patch("records", record._id, {
      revision: record.revision + 1, proposalCount: (record.proposalCount ?? 0) + 1,
    });
    return { id, reason, context, change, state: "pending" };
  },
});

export const respond = mutation({
  args: {
    recordId: v.id("records"), proposalId: v.id("proposals"),
    decision: v.union(v.literal("accept"), v.literal("decline")),
  },
  returns: v.object({ proposalId: v.id("proposals"), state: closedState }),
  handler: async (ctx, { recordId, proposalId, decision }): Promise<ProposalReceipt> => {
    const record = await requireActiveRecord(ctx, recordId);
    const proposal = await ctx.db.get("proposals", proposalId);
    if (proposal?.recordId !== recordId) throw new ConvexError("INVALID_PROPOSAL");
    if (proposal.state !== "pending") return { proposalId, state: proposal.state };

    async function close(state: ProposalReceipt["state"]) {
      await ctx.db.patch("proposals", proposalId, { state });
      await ctx.db.patch("records", recordId, { revision: record.revision + 1 });
      return { proposalId, state };
    }
    const turn = await findTurn(ctx, proposal);
    if (!turn?.current || turn.proposalId !== proposalId) return close("retired");
    if (decision === "decline") return close("declined");
    for (const { week, version } of proposal.versions) {
      if (((await weekVersion(ctx, recordId, week))?.version ?? 0) !== version) return close("stale");
    }
    const { apply, weeks } = await prepare(ctx, record, proposal.change);
    await apply();
    await bumpWeeks(ctx, recordId, weeks);
    await recomputeDue(ctx, recordId, Date.now());
    return close("applied");
  },
});
