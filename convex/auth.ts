import { setupGoogle, vGoogleProfile } from "@convex-dev/auth/methods/google/server";
import { setupConvexAuth } from "@convex-dev/auth/server";
import { v } from "convex/values";
import { components, internal } from "./_generated/api";
import { env, internalMutation } from "./_generated/server";

const googleMethod = v.object({
  name: v.literal("google"),
  profile: vGoogleProfile,
});

export const createGoogleUser = internalMutation({
  args: { method: googleMethod },
  returns: v.id("users"),
  handler: async (ctx) => ctx.db.insert("users", {}),
});

export const syncGoogleEmail = internalMutation({
  args: { userId: v.id("users"), method: googleMethod },
  returns: v.null(),
  handler: async (ctx, { userId, method: { profile } }) => {
    await ctx.db.patch("users", userId, {
      verifiedEmail: profile.emailVerified ? profile.email : undefined,
    });
    return null;
  },
});

const auth = setupConvexAuth({ component: components.auth });

export const { signOut, refreshSession, isAuthenticated } = auth;
export const { startSignInWithGoogle, completeSignInWithGoogle } = setupGoogle(auth, {
  component: components.authGoogle,
  allowedRedirectOrigins: [env.SITE_URL ?? "http://localhost:5173"],
}).attachUserCallbacks({
  createUser: internal.auth.createGoogleUser,
  onSignIn: internal.auth.syncGoogleEmail,
});
