import { convexTest } from "convex-test";
import { vi } from "vitest";
import schema from "./schema";
import type { Auth } from "convex/server";
import { api, internal } from "./_generated/api";
import type { GenericId } from "convex/values";

vi.mock(import("@convex-dev/auth/server"), async (importOriginal) => ({
  ...await importOriginal(),
  getAuthUserId: async <UsersTable extends string = "users">(ctx: { auth: Auth }) => {
    const identity = await ctx.auth.getUserIdentity();
    return identity ? identity.subject as GenericId<UsersTable> : null;
  },
}));

const modules = import.meta.glob("./**/*.ts");

export async function newPilot() {
  const t = convexTest(schema, modules);
  const [aliceId, bobId, uninvitedId] = await t.run(async (ctx) => [
    await ctx.db.insert("users", { verifiedEmail: "Alice@example.test" }),
    await ctx.db.insert("users", { verifiedEmail: "bob@example.test" }),
    await ctx.db.insert("users", { verifiedEmail: "uninvited@example.test" }),
  ]);
  await t.mutation(internal.pilot.setInvite, { email: "alice@example.test", enabled: true });
  await t.mutation(internal.pilot.setInvite, { email: "bob@example.test", enabled: true });

  return {
    t,
    alice: t.withIdentity({ subject: aliceId }),
    bob: t.withIdentity({ subject: bobId }),
    uninvited: t.withIdentity({ subject: uninvitedId }),
  };
}

export function startFixtureRecord(
  actor: Awaited<ReturnType<typeof newPilot>>["alice"],
  timeZone = "America/Chicago",
) {
  return actor.mutation(api.records.start, { timeZone });
}
