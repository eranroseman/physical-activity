import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export default defineSchema({
  users: defineTable({ verifiedEmail: v.optional(v.string()) }),
  records: defineTable({
    accountId: v.id("users"),
    state: v.union(v.literal("active"), v.literal("deleting")),
    revision: v.number(),
    timeZone: v.string(),
  }).index("by_account_state", ["accountId", "state"]),
  invitations: defineTable({
    email: v.string(),
    enabled: v.boolean(),
  }).index("by_email", ["email"]),
});
