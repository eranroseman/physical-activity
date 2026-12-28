import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export const activityFields = {
  type: v.string(),
  date: v.string(),
  minutes: v.union(v.number(), v.null()),
  start: v.optional(v.string()),
  intensity: v.optional(v.string()),
  notes: v.optional(v.string()),
};

export const plannedFields = {
  type: v.string(),
  intensity: v.string(),
  minutes: v.number(),
  date: v.union(v.string(), v.null()),
  schedule: v.string(),
  localTime: v.optional(v.string()),
  fallback: v.optional(v.object({ condition: v.string(), type: v.string(), minutes: v.number() })),
};

const planState = v.union(v.literal("active"), v.literal("skipped"), v.literal("removed"));
const planProjection = {
  effective: v.object(plannedFields),
  effectiveWeek: v.string(),
  state: planState,
  version: v.number(),
};

export const linkDecision = v.union(
  v.object({ basis: v.literal("attempt") }),
  v.object({ basis: v.literal("fallback"), condition: v.string() }),
  v.object({ basis: v.literal("substitution"), fingerprint: v.string() }),
);

export default defineSchema({
  users: defineTable({ verifiedEmail: v.optional(v.string()) }),
  records: defineTable({
    accountId: v.id("users"),
    state: v.union(v.literal("active"), v.literal("deleting")),
    revision: v.number(),
    completedActivityCount: v.optional(v.number()),
    timeZone: v.string(),
    weeklyPlanCount: v.optional(v.number()),
    plannedActivityCount: v.optional(v.number()),
  }).index("by_account_state", ["accountId", "state"]),
  activities: defineTable({
    recordId: v.id("records"),
    version: v.number(),
    ...activityFields,
  }).index("by_record_date", ["recordId", "date"]),
  activityReceipts: defineTable({
    recordId: v.id("records"),
    submissionId: v.string(),
    activityId: v.id("activities"),
    status: v.union(v.literal("saved"), v.literal("removed")),
    digest: v.optional(v.string()),
  }).index("by_record_submission", ["recordId", "submissionId"])
    .index("by_record_activity", ["recordId", "activityId"]),
  weeklyPlans: defineTable({
    recordId: v.id("records"),
    week: v.string(),
  }).index("by_record_week", ["recordId", "week"]),
  plannedActivities: defineTable({
    recordId: v.id("records"),
    planId: v.id("weeklyPlans"),
    original: v.object(plannedFields),
    originalWeek: v.string(),
    ...planProjection,
  }).index("by_record_original_week", ["recordId", "originalWeek"])
    .index("by_record_effective_week", ["recordId", "effectiveWeek"]),
  planRevisions: defineTable({
    recordId: v.id("records"),
    plannedId: v.id("plannedActivities"),
    ...planProjection,
  }).index("by_record_planned_version", ["recordId", "plannedId", "version"]),
  activityLinks: defineTable({
    recordId: v.id("records"),
    plannedId: v.id("plannedActivities"),
    activityId: v.id("activities"),
    decision: linkDecision,
  }).index("by_record_planned", ["recordId", "plannedId"])
    .index("by_record_activity", ["recordId", "activityId"]),
  weekVersions: defineTable({
    recordId: v.id("records"),
    week: v.string(),
    version: v.number(),
  }).index("by_record_week", ["recordId", "week"]),
  invitations: defineTable({
    email: v.string(),
    enabled: v.boolean(),
  }).index("by_email", ["email"]),
});
