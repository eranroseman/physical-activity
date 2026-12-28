import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

export default defineSchema({
  users: defineTable({ verifiedEmail: v.optional(v.string()) }),
  invitations: defineTable({
    email: v.string(),
    enabled: v.boolean(),
  }).index("by_email", ["email"]),
});
