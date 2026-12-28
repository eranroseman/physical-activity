import { getAuthUserId } from "@convex-dev/auth/server";
import { ConvexError, v } from "convex/values";
import type { Id } from "./_generated/dataModel";
import { internalMutation, query, type MutationCtx, type QueryCtx } from "./_generated/server";

type Pilot = { accountId: Id<"users">; verifiedEmail: string };
type Viewer = { status: "signedOut" | "invitationRequired" | "admitted" };

function findInvite(ctx: QueryCtx | MutationCtx, email: string) {
  return ctx.db
    .query("invitations")
    .withIndex("by_email", (q) => q.eq("email", email.trim().toLowerCase()))
    .unique();
}

/** Check current admission for a trusted server-side user ID, such as one read by a scheduled job. */
export async function getPilotForUser(
  ctx: QueryCtx | MutationCtx,
  userId: Id<"users">,
): Promise<Pilot | null> {
  const user = await ctx.db.get("users", userId);
  const verifiedEmail = user?.verifiedEmail;
  if (!verifiedEmail) return null;

  const invite = await findInvite(ctx, verifiedEmail);
  return invite?.enabled ? { accountId: userId, verifiedEmail } : null;
}

export async function requirePilot(ctx: QueryCtx | MutationCtx): Promise<Pilot> {
  const userId = await getAuthUserId(ctx);
  if (!userId) throw new ConvexError("SIGN_IN_REQUIRED");

  const pilot = await getPilotForUser(ctx, userId);
  if (!pilot) throw new ConvexError("INVITATION_REQUIRED");
  return pilot;
}

export const viewer = query({
  args: {},
  returns: v.object({
    status: v.union(v.literal("signedOut"), v.literal("invitationRequired"), v.literal("admitted")),
  }),
  handler: async (ctx): Promise<Viewer> => {
    const userId = await getAuthUserId(ctx);
    if (!userId) return { status: "signedOut" };

    const pilot = await getPilotForUser(ctx, userId);
    return { status: pilot ? "admitted" : "invitationRequired" };
  },
});

export const setInvite = internalMutation({
  args: { email: v.string(), enabled: v.boolean() },
  handler: async (ctx, { email, enabled }): Promise<void> => {
    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail) throw new ConvexError("EMAIL_REQUIRED");

    const invite = await findInvite(ctx, normalizedEmail);
    if (invite) {
      await ctx.db.patch("invitations", invite._id, { enabled });
    } else {
      await ctx.db.insert("invitations", { email: normalizedEmail, enabled });
    }
  },
});
