import { expect, test, vi } from "vitest";
import { api, internal } from "./_generated/api";
import { assessOutcome, needsFollowUp, substitutionFingerprint, validatePlannedDraft } from "./domain/outcomes";
import { newPilot, startFixtureRecord } from "./test.setup";
import { seedWeek45 } from "./weekFixtures";

const asOf = "2026-12-20";
const week = "2026-W51";

test("a week's known minutes are independent of its plan outcomes", async () => {
  const { t, alice, bob } = await newPilot();
  const recordId = await startFixtureRecord(alice);
  const { fridayId, danceId } = await seedWeek45(t, recordId);
  const args = { week, asOf };
  const summary = await alice.query(api.weekly.get, args);
  expect(summary).toMatchObject({
    counts: { fulfilled: 1, partial: 1, skipped: 0, unknown: 1 },
    knownMinutes: 45,
    totalActivities: 3,
    missingDurations: 0,
    activeDays: 3,
    open: true,
  });
  const friday = summary.planned.find(({ id }) => id === fridayId)!;
  expect(friday.outcome).toEqual({ status: "unknown", reason: "no_link" });
  const dance = summary.activities.find(({ id }) => id === danceId)!;
  const link = { basis: "attempt" as const, activityId: danceId };
  const untimed = assessOutcome(friday, link, { ...dance, type: "WALK", minutes: null });
  expect(untimed).toMatchObject({ status: "unknown", reason: "untimed_attempt" });
  expect(needsFollowUp(untimed)).toBe(false);
  const incompatible = assessOutcome(friday, link, dance);
  expect(incompatible).toMatchObject({ status: "unknown", reason: "incompatible_link" });
  expect(needsFollowUp(incompatible)).toBe(true);

  await startFixtureRecord(bob);
  await expect(bob.query(api.weekly.get, args)).resolves.toMatchObject({ planned: [], activities: [] });
  await expect(t.query(api.weekly.get, args)).rejects.toThrow("SIGN_IN_REQUIRED");
});

test("the same planned activity moves to a new week", async () => {
  const { t, alice } = await newPilot();
  const recordId = await startFixtureRecord(alice);
  const plannedId = await t.run(async ({ db }) => {
    const original = {
      date: "2026-12-20", type: "Walk", intensity: "moderate", minutes: 30, schedule: "After lunch",
    };
    const effective = { ...original, date: "2026-12-21" };
    const planId = await db.insert("weeklyPlans", { recordId, week });
    const plannedId = await db.insert("plannedActivities", {
      recordId, planId, original, originalWeek: week, effective, effectiveWeek: "2026-W52",
      state: "active", version: 2,
    });
    await db.insert("planRevisions", {
      recordId, plannedId, version: 2, effective, effectiveWeek: "2026-W52", state: "active",
    });
    return plannedId;
  });
  const origin = await alice.query(api.weekly.get, { week, asOf });
  const destination = await alice.query(api.weekly.get, { week: "2026-W52", asOf });
  expect(origin.rescheduled).toContain(plannedId);
  expect(origin.planned).toEqual([]);
  expect(destination.planned.map(({ id }) => id)).toEqual([plannedId]);
  expect(origin.counts.unknown + destination.counts.unknown).toBe(1);
});

test("the weekly projection tracks substitutions through edits and removal", async () => {
  const { t, alice } = await newPilot();
  const recordId = await startFixtureRecord(alice);
  const { fridayId, danceId } = await seedWeek45(t, recordId);
  const summary = () => alice.query(api.weekly.get, { week, asOf });
  const initial = await summary();
  const { id, version, entryLabel, ...activity } = initial.activities.find((item) => item.id === danceId)!;
  await t.run(({ db }) => db.insert("activityLinks", {
    recordId, plannedId: fridayId, activityId: danceId,
    decision: { basis: "substitution", fingerprint: substitutionFingerprint({ id, ...activity }) },
  }));
  const inputs = { recordId, activityId: id, expectedVersion: version };
  await alice.mutation(api.activities.correct, { ...inputs, activity: { ...activity, notes: "New note" } });
  await expect(summary()).resolves.toMatchObject({ counts: { fulfilled: 2, partial: 1 }, knownMinutes: 45 });
  await alice.mutation(api.activities.correct, {
    ...inputs, expectedVersion: version + 1, activity: { ...activity, minutes: 26 },
  });
  expect((await summary()).planned.find((planned) => planned.id === fridayId)?.outcome)
    .toMatchObject({ status: "unknown", reason: "incompatible_link" });
  await alice.mutation(api.activities.remove, { ...inputs, expectedVersion: version + 2 });
  const after = await summary();
  expect(after.planned.find((planned) => planned.id === fridayId)?.outcome)
    .toEqual({ status: "unknown", reason: "no_link" });
  expect(after).toMatchObject({ knownMinutes: 20, totalActivities: 2 });
});

test("an explicitly timed plan validates its local wall time", () => {
  const draft = { type: "Walk", minutes: 10, intensity: "moderate", date: null, schedule: "Before breakfast" };
  expect(validatePlannedDraft({ ...draft, localTime: "06:30" })).toMatchObject({ localTime: "06:30" });
  expect(() => validatePlannedDraft({ ...draft, localTime: "24:00" })).toThrow("INVALID_LOCAL_TIME");
});

test("deleting a record purges private plan data", async () => {
  vi.useFakeTimers();
  try {
    const { t, alice } = await newPilot();
    const recordId = await startFixtureRecord(alice);
    const { mondayId } = await seedWeek45(t, recordId);
    await t.run(async ({ db }) => {
      const monday = (await db.get("plannedActivities", mondayId))!;
      await db.insert("planRevisions", {
        recordId, plannedId: mondayId, effective: monday.effective, effectiveWeek: week,
        state: "active", version: 2,
      });
    });
    const preview = await alice.query(api.records.previewDeletion, { recordId });
    expect(preview.counts).toEqual({ records: 1, activities: 3, weeklyPlans: 1, plannedActivities: 3 });
    await alice.mutation(api.records.confirmDeletion, { recordId, revision: preview.revision });
    await expect(alice.query(api.weekly.get, { week, asOf })).rejects.toThrow("ACTIVE_RECORD_REQUIRED");
    await t.mutation(internal.records.purge, { recordId });
    await t.finishAllScheduledFunctions(vi.runAllTimers);
    const ownedTables = ["weeklyPlans", "plannedActivities", "planRevisions", "activityLinks", "weekVersions"] as const;
    await t.run(async ({ db }) => {
      for (const table of ownedTables) expect(await db.query(table).collect()).toEqual([]);
    });
  } finally {
    vi.useRealTimers();
  }
});
