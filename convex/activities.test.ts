import { expect, test, vi } from "vitest";
import { api, internal } from "./_generated/api";
import { newPilot, startFixtureRecord } from "./test.setup";
import { weekBounds, weekOf } from "./domain/calendar";

const activity = { type: "Walk", date: "2026-12-20", minutes: null, notes: "Park" };

test("retries reuse the receipt without merging separate outings", async () => {
  const { t, alice, bob, uninvited } = await newPilot();
  const recordId = await startFixtureRecord(alice);
  const input = { recordId, submissionId: "first", activity };
  const initialPreview = await alice.query(api.records.previewDeletion, { recordId });
  await expect(t.mutation(api.activities.log, input)).rejects.toThrow("SIGN_IN_REQUIRED");
  await expect(uninvited.mutation(api.activities.log, input)).rejects.toThrow("INVITATION_REQUIRED");
  await expect(bob.mutation(api.activities.log, input)).rejects.toThrow("STALE_RECORD");
  await expect(alice.mutation(api.activities.log, {
    ...input, activity: { ...activity, date: "2026-02-30" },
  })).rejects.toThrow("INVALID_DATE");

  const firstReceipt = await alice.mutation(api.activities.log, input);
  expect(firstReceipt.status).toBe("saved");
  await expect(alice.mutation(api.records.confirmDeletion, {
    recordId, revision: initialPreview.revision,
  })).resolves.toBe("stale");
  const retryReceipt = await alice.mutation(api.activities.log, {
    ...input, activity: { ...activity, type: " Walk ", notes: " Park " },
  });
  expect(retryReceipt).toEqual(firstReceipt);
  await expect(alice.mutation(api.activities.log, {
    ...input, activity: { ...activity, minutes: 20 },
  })).rejects.toThrow("SUBMISSION_MISMATCH");

  const secondReceipt = await alice.mutation(api.activities.log, { ...input, submissionId: "second" });
  expect(secondReceipt.activityId).not.toBe(firstReceipt.activityId);
  await expect(t.run((ctx) => ctx.db.get("activities", firstReceipt.activityId)))
    .resolves.toMatchObject({ minutes: null });

  const correction = {
    recordId,
    activityId: firstReceipt.activityId,
    expectedVersion: 1,
    activity: { ...activity, date: "2026-12-21", minutes: 20 },
  };
  const bobsRecordId = await startFixtureRecord(bob);
  await expect(bob.mutation(api.activities.correct, { ...correction, recordId: bobsRecordId }))
    .rejects.toThrow("STALE_ACTIVITY");
  await expect(alice.mutation(api.activities.correct, correction)).resolves.toEqual({
    activityId: firstReceipt.activityId, version: 2,
  });
  await expect(t.run((ctx) => ctx.db.get("activities", firstReceipt.activityId)))
    .resolves.toMatchObject({ date: "2026-12-21", version: 2 });
  await expect(alice.mutation(api.activities.correct, { ...correction, expectedVersion: 2 }))
    .resolves.toEqual({ activityId: firstReceipt.activityId, version: 2 });
  await expect(alice.mutation(api.activities.correct, correction)).rejects.toThrow("STALE_ACTIVITY");
  await expect(alice.mutation(api.activities.log, input)).resolves.toEqual(firstReceipt);

  const removal = { recordId, activityId: firstReceipt.activityId, expectedVersion: 2 };
  await expect(alice.mutation(api.activities.remove, { ...removal, expectedVersion: 1 }))
    .rejects.toThrow("STALE_ACTIVITY");
  const removedReceipt = { activityId: firstReceipt.activityId, status: "removed" };
  await expect(alice.mutation(api.activities.remove, removal)).resolves.toEqual(removedReceipt);
  await expect(alice.mutation(api.activities.log, { ...input, activity: correction.activity }))
    .resolves.toEqual(removedReceipt);
  await expect(t.run((ctx) => ctx.db.get("activities", firstReceipt.activityId))).resolves.toBeNull();
  const receipt = await t.run((ctx) => ctx.db.query("activityReceipts").withIndex(
    "by_record_submission", (q) => q.eq("recordId", recordId).eq("submissionId", "first"),
  ).unique());
  expect(receipt).not.toHaveProperty("digest");
  const preview = await alice.query(api.records.previewDeletion, { recordId });
  expect(preview).toMatchObject({
    revision: 4, counts: { records: 1, activities: 1 },
  });
});

test("an obsolete record cannot replay a submission", async () => {
  vi.useFakeTimers();
  try {
    const { t, alice } = await newPilot();
    const recordId = await startFixtureRecord(alice);
    const input = { recordId, submissionId: "first", activity };
    await alice.mutation(api.activities.log, input);
    await t.run(async (ctx) => {
      // Exceed the purge batch in both child tables.
      for (let index = 0; index < 100; index++) {
        const activityId = await ctx.db.insert("activities", { ...activity, recordId, version: 1 });
        await ctx.db.insert("activityReceipts", {
          recordId, activityId, submissionId: `fixture-${index}`, status: "saved", digest: "fixture",
        });
      }
      await ctx.db.patch("records", recordId, { completedActivityCount: 101 });
    });
    const { revision, counts } = await alice.query(api.records.previewDeletion, { recordId });
    expect(counts).toEqual({ records: 1, activities: 101 });
    await alice.mutation(api.records.confirmDeletion, { recordId, revision });
    await expect(alice.mutation(api.activities.log, input)).rejects.toThrow("STALE_RECORD");
    const replacementId = await startFixtureRecord(alice);
    const replacement = await alice.mutation(api.activities.log, { ...input, recordId: replacementId });
    await t.finishAllScheduledFunctions(vi.runAllTimers);
    await expect(alice.mutation(api.activities.log, input)).rejects.toThrow("STALE_RECORD");
    await expect(t.run(async (ctx) => ({
      activities: (await ctx.db.query("activities").collect()).map((row) => row._id),
      receipts: (await ctx.db.query("activityReceipts").collect()).map((row) => row.recordId),
    }))).resolves.toEqual({ activities: [replacement.activityId], receipts: [replacementId] });
    await t.mutation(internal.pilot.setInvite, { email: "alice@example.test", enabled: false });
    await expect(alice.mutation(api.activities.log, input)).rejects.toThrow("INVITATION_REQUIRED");
  } finally {
    vi.useRealTimers();
  }
});

test("uses Monday through Sunday across ISO week years", () => {
  expect(weekOf("2027-01-01")).toBe("2026-W53");
  expect(weekBounds("2026-W53")).toEqual({ start: "2026-12-28", end: "2027-01-03" });
  expect(() => weekOf("2026-02-30")).toThrow("INVALID_DATE");
  expect(() => weekBounds("2025-W53")).toThrow("INVALID_WEEK");
});
