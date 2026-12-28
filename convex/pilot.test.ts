import { expect, test } from "vitest";
import { api, internal } from "./_generated/api";
import { newPilot } from "./test.setup";

test("admits only verified invited accounts", async () => {
  const { t, alice, uninvited } = await newPilot();
  const unverifiedId = await t.run((ctx) => ctx.db.insert("users", {}));
  const unverified = t.withIdentity({
    subject: unverifiedId,
    email: "alice@example.test",
    emailVerified: true,
  });

  await expect(t.query(api.pilot.viewer, {})).resolves.toEqual({ status: "signedOut" });
  await expect(uninvited.query(api.pilot.viewer, {})).resolves.toEqual({
    status: "invitationRequired",
  });
  await expect(unverified.query(api.pilot.viewer, {})).resolves.toEqual({
    status: "invitationRequired",
  });
  await expect(alice.query(api.pilot.viewer, {})).resolves.toEqual({ status: "admitted" });
});

test("revokes a live session’s access", async () => {
  const { t, alice } = await newPilot();
  await expect(alice.query(api.pilot.viewer, {})).resolves.toEqual({ status: "admitted" });
  await t.mutation(internal.pilot.setInvite, { email: "ALICE@example.test", enabled: false });
  await expect(alice.query(api.pilot.viewer, {})).resolves.toEqual({
    status: "invitationRequired",
  });
});

test("uses the latest verified Google address for admission", async () => {
  const { t } = await newPilot();
  const verifiedProfile = {
    id: "fictional-google-account",
    email: "alice@example.test",
    emailVerified: true,
  };
  const method = { name: "google" as const, profile: verifiedProfile };
  const userId = await t.mutation(internal.auth.createGoogleUser, { method });
  const caller = t.withIdentity({ subject: userId });

  await t.mutation(internal.auth.syncGoogleEmail, { userId, method });
  await expect(caller.query(api.pilot.viewer, {})).resolves.toEqual({ status: "admitted" });

  await t.mutation(internal.auth.syncGoogleEmail, {
    userId,
    method: { ...method, profile: { ...verifiedProfile, email: "changed@example.test" } },
  });
  await expect(caller.query(api.pilot.viewer, {})).resolves.toEqual({
    status: "invitationRequired",
  });

  await t.mutation(internal.auth.syncGoogleEmail, { userId, method });
  await t.mutation(internal.auth.syncGoogleEmail, {
    userId,
    method: { ...method, profile: { ...verifiedProfile, emailVerified: false } },
  });
  await expect(caller.query(api.pilot.viewer, {})).resolves.toEqual({
    status: "invitationRequired",
  });
  await expect(t.run((ctx) => ctx.db.get("users", userId))).resolves.not.toHaveProperty(
    "verifiedEmail",
  );
});
