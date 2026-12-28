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

export default defineSchema({
  users: defineTable({ verifiedEmail: v.optional(v.string()) }),
  records: defineTable({
    accountId: v.id("users"),
    state: v.union(v.literal("active"), v.literal("deleting")),
    revision: v.number(),
    completedActivityCount: v.optional(v.number()),
    timeZone: v.string(),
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
  invitations: defineTable({
    email: v.string(),
    enabled: v.boolean(),
  }).index("by_email", ["email"]),
});
