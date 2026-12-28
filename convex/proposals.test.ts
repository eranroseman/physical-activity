import { expect, test, vi } from "vitest";
import { api, internal } from "./_generated/api";
import type { PlanChange, ProposalView } from "./proposals";
import { newPilot, startFixtureRecord } from "./test.setup";
import { seedWeek45 } from "./weekFixtures";

const week = "2026-W51";
const activity = { type: "Walk", date: "2026-12-18", minutes: 30 };
const draft = { ...activity, intensity: "moderate", schedule: "Breakfast", localTime: "08:00" };

async function setup() {
  const { t, alice, bob } = await newPilot();
  const recordId = await startFixtureRecord(alice);
  const ids = await seedWeek45(t, recordId);
  const turn = { recordId, conversationId: "tab", turnId: "first" };
  const advance = (turnId: string) => alice.mutation(internal.proposals.advanceTurn, { ...turn, turnId });
  await advance(turn.turnId);
  const offer = (change: PlanChange, turnId = turn.turnId) =>
    alice.mutation(internal.proposals.offer, { ...turn, turnId, reason: "Fits your schedule", change });
  const respond = ({ id }: ProposalView, decision: "accept" | "decline" = "accept") =>
    alice.mutation(api.proposals.respond, { recordId, proposalId: id, decision });
  const summary = (which = week) => alice.query(api.weekly.get, { week: which, asOf: activity.date });
  const link = {
    kind: "linkActivity", plannedId: ids.fridayId, activityId: ids.danceId, basis: "substitution",
  } as const;
  return { ...ids, recordId, t, alice, bob, turn, advance, offer, respond, summary, link };
}

test("a confirmed substitution reuses the dance without double counting", async () => {
  const { alice, recordId, offer, respond, summary, link, fridayId, danceId } = await setup();
  const proposal = await offer(link);
  expect(proposal).toMatchObject({ state: "pending", change: link });
  expect((await summary()).knownMinutes).toBe(45);
  const { id, version, entryLabel, ...dance } = (await summary()).activities.find((item) => item.id === danceId)!;
  const args = { recordId, activityId: id, expectedVersion: version };
  await alice.mutation(api.activities.correct, { ...args, activity: { ...dance, notes: "Note" } });
  await expect(respond(proposal)).resolves.toMatchObject({ state: "applied" });
  const outcome = async () => (await summary()).planned.find((item) => item.id === fridayId)?.outcome;
  await expect(summary()).resolves.toMatchObject({ knownMinutes: 45, counts: { fulfilled: 2, partial: 1 } });
  await expect(outcome()).resolves.toEqual({ status: "fulfilled", activityId: danceId });
  await alice.mutation(api.activities.correct, { ...args, expectedVersion: 2, activity: dance });
  await expect(outcome()).resolves.toMatchObject({ status: "fulfilled" });
  await alice.mutation(api.activities.correct, { ...args, expectedVersion: 3, activity: { ...dance, minutes: 26 } });
  await expect(outcome()).resolves.toMatchObject({ reason: "incompatible_link" });
  await alice.mutation(api.activities.remove, { ...args, expectedVersion: 4 });
  await expect(outcome()).resolves.toEqual({ status: "unknown", reason: "no_link" });
});

test("only the current turn can offer a change", async () => {
  const { advance, offer, respond, link } = await setup();
  const old = await offer(link);
  await advance("second");
  await expect(respond(old)).resolves.toMatchObject({ state: "retired" });
  const current = await offer(link, "second");
  await advance("second");
  await expect(advance("first")).rejects.toThrow("STALE_TURN");
  await expect(offer(link)).rejects.toThrow("STALE_TURN");
  await expect(offer(link, "second")).resolves.toEqual(current);
  await expect(respond(current, "decline")).resolves.toMatchObject({ state: "declined" });
  await expect(respond(current)).resolves.toMatchObject({ state: "declined" });
});

test("only a caller's current proposal can be accepted", async () => {
  const { alice, bob, recordId, advance, offer, respond, summary, link, danceId } = await setup();
  const proposal = await offer(link);
  const bobsRecord = await startFixtureRecord(bob);
  const args = { recordId, proposalId: proposal.id, decision: "accept" as const };
  await expect(bob.mutation(api.proposals.respond, args)).rejects.toThrow();
  await expect(bob.mutation(api.proposals.respond, { ...args, recordId: bobsRecord })).rejects.toThrow();
  await alice.mutation(api.activities.log, { recordId, submissionId: "next", activity: { ...activity, date: "2026-12-21" } });
  const receipt = await respond(proposal);
  expect(receipt).toEqual({ proposalId: proposal.id, state: "applied" });
  await advance("second");
  await expect(respond(proposal)).resolves.toEqual(receipt);
  await expect(summary()).resolves.toMatchObject({ counts: { fulfilled: 2 } });
  const pending = await offer({ kind: "skipActivity", plannedId: link.plannedId }, "second");
  await alice.mutation(api.activities.correct, {
    recordId, activityId: danceId, expectedVersion: 1, activity: { ...activity, date: "2026-12-22" },
  });
  await expect(respond(pending)).resolves.toMatchObject({ state: "stale" });
});

test("an explicit compatible attempt claims an open plan once", async () => {
  const { alice, recordId, fridayId, summary } = await setup();
  const input = { recordId, activity, submissionId: "independent" };
  await alice.mutation(api.activities.log, input);
  await expect(alice.mutation(api.activities.log, { ...input, plannedId: fridayId })).rejects.toThrow("SUBMISSION_MISMATCH");
  await alice.mutation(api.activities.log, {
    ...input, plannedId: fridayId, submissionId: "dance", activity: { ...activity, type: "Dance" },
  });
  await expect(summary()).resolves.toMatchObject({ counts: { unknown: 1 } });
  const attempt = { ...input, plannedId: fridayId, submissionId: "first" };
  const first = await alice.mutation(api.activities.log, attempt);
  await alice.mutation(api.activities.log, { ...attempt, submissionId: "second" });
  const after = await summary();
  expect(after.totalActivities).toBe(7);
  expect(after.planned.find(({ id }) => id === fridayId)?.outcome.activityId).toBe(first.activityId);
});

test("replacing or dropping a link preserves both outings and does not steal another plan's outing", async () => {
  const { offer, advance, respond, summary, link, walkId, mondayId, indoorId } = await setup();
  await expect(offer({ ...link, activityId: walkId })).rejects.toThrow("ACTIVITY_ALREADY_LINKED");
  const replacement = await offer({ ...link, plannedId: mondayId });
  expect(replacement.context?.join(" ")).toContain("Indoor walk");
  await respond(replacement);
  await advance("second");
  await expect(offer({ ...link, activityId: indoorId, basis: "fallback", condition: "heat" }, "second"))
    .rejects.toThrow("INVALID_FALLBACK");
  const fallback = await offer({ ...link, activityId: indoorId, basis: "fallback", condition: "rain" }, "second");
  await respond(fallback);
  await expect(summary()).resolves.toMatchObject({ counts: { fulfilled: 2, partial: 1 } });
  await advance("third");
  await respond(await offer({ kind: "removePlannedActivity", plannedId: mondayId }, "third"));
  await expect(summary()).resolves.toMatchObject({ knownMinutes: 45, totalActivities: 3, counts: { fulfilled: 1 } });
});

test("creates a validated plan, adds an open day, and retains the original and every revision", async () => {
  const { t, alice, recordId, offer, advance, respond, summary } = await setup();
  const next = "2026-W52";
  const create = { kind: "createWeek", week: next, activities: [draft] } as const;
  await expect(offer({ ...create, activities: [draft] })).rejects.toThrow("WRONG_WEEK");
  const monday = { ...draft, date: "2026-12-21" };
  await expect(offer({ ...create, activities: [{ ...monday, localTime: "24:00" }] })).rejects.toThrow("INVALID_LOCAL_TIME");
  const proposal = await offer({ ...create, activities: [monday] });
  expect((await summary(next)).planned).toHaveLength(0);
  await respond(proposal);
  await respond(proposal);
  await advance("add");
  await expect(offer({ ...create, activities: [monday] }, "add")).rejects.toThrow("PLAN_EXISTS");
  await respond(await offer({ kind: "addActivity", week: next, activity: { ...draft, date: null } }, "add"));
  const items = (await summary(next)).planned;
  expect(items).toHaveLength(2);
  expect(items[0]).toMatchObject({ date: null, localTime: "08:00" });
  const plannedId = items[1].id;
  await advance("skip");
  await respond(await offer({ kind: "skipActivity", plannedId }, "skip"));
  await advance("revise");
  await respond(await offer({ kind: "reviseActivity", plannedId, patch: { date: activity.date } }, "revise"));
  expect((await summary(next)).rescheduled).toEqual([plannedId]);
  expect((await summary()).planned.find((item) => item.id === plannedId)).toMatchObject({
    date: activity.date, localTime: "08:00", outcome: { status: "skipped" },
  });
  await expect(t.run(({ db }) => db.get("plannedActivities", plannedId)))
    .resolves.toMatchObject({ original: monday, version: 3 });
  expect(await t.run(({ db }) => db.query("planRevisions").collect())).toHaveLength(2);
  await expect(alice.query(api.records.previewDeletion, { recordId })).resolves.toMatchObject({
    counts: { weeklyPlans: 2, plannedActivities: 5, proposals: 4 },
  });
});

test.each(["2026-12-18", "2026-12-21", "2026-12-28", "2027-01-04"])(
  "a change on %s in the original, effective, destination or linked week invalidates a move",
  async (date) => {
    const { offer, advance, respond, fridayId, alice, recordId, link } = await setup();
    const { activityId } = await alice.mutation(api.activities.log, {
      recordId, submissionId: "other", activity: { ...activity, date: "2027-01-04" },
    });
    await respond(await offer({ ...link, activityId, basis: "attempt" }));
    const move = { kind: "reviseActivity", plannedId: fridayId, patch: { date: "2026-12-21" } } as const;
    await advance("move");
    await respond(await offer(move, "move"));
    await advance("again");
    const pending = await offer({ ...move, patch: { date: "2026-12-28" } }, "again");
    await alice.mutation(api.activities.log, { recordId, submissionId: "changed", activity: { ...activity, date } });
    await expect(respond(pending)).resolves.toMatchObject({ state: "stale" });
  },
);

test("deletion previews track offers and purge turns and proposals", async () => {
  vi.useFakeTimers();
  try {
    const { t, alice, recordId, offer, respond, link } = await setup();
    const preview = () => alice.query(api.records.previewDeletion, { recordId });
    const initial = await preview();
    const pending = await offer(link);
    await expect(alice.mutation(api.records.confirmDeletion, { recordId, revision: initial.revision }))
      .resolves.toBe("stale");
    await alice.mutation(api.records.confirmDeletion, { recordId, revision: (await preview()).revision });
    await startFixtureRecord(alice);
    await expect(respond(pending)).rejects.toThrow("ACTIVE_RECORD_REQUIRED");
    await t.finishAllScheduledFunctions(vi.runAllTimers);
    await t.run(async ({ db }) => {
      for (const table of ["proposals", "coachTurns"] as const) expect(await db.query(table).collect()).toEqual([]);
    });
  } finally {
    vi.useRealTimers();
  }
});

test("turns are scoped to each record and conversation, including retries", async () => {
  const { alice, bob, t, turn, link, offer, respond, recordId } = await setup();
  const other = { ...turn, conversationId: "other" };
  const bobsRecord = await startFixtureRecord(bob);
  const bobsTurn = { ...turn, recordId: bobsRecord };
  await bob.mutation(internal.proposals.advanceTurn, bobsTurn);
  await expect(bob.mutation(internal.proposals.offer, { ...bobsTurn, reason: "Walk", change: link }))
    .rejects.toThrow("INVALID_PLANNED_ACTIVITY");
  await expect(bob.mutation(api.activities.log, {
    recordId: bobsRecord, submissionId: "attempt", plannedId: link.plannedId, activity,
  })).rejects.toThrow("INVALID_PLANNED_ACTIVITY");
  await expect(offer(link)).resolves.toMatchObject({ state: "pending" });
  await expect(offer({ kind: "skipActivity", plannedId: link.plannedId })).rejects.toThrow("TURN_ALREADY_OFFERED");
  await alice.mutation(internal.proposals.advanceTurn, other);
  const different = await alice.mutation(internal.proposals.offer, { ...other, reason: "Walk", change: link });
  await respond(await offer(link));
  await expect(respond(different)).resolves.toMatchObject({ state: "stale" });
  await t.mutation(internal.pilot.setInvite, { email: "alice@example.test", enabled: false });
  await expect(alice.mutation(api.proposals.respond, { recordId, proposalId: different.id, decision: "accept" }))
    .rejects.toThrow("INVITATION_REQUIRED");
});

test("identical outings have distinct stable entry numbers in the week and replacement review", async () => {
  const { alice, recordId, offer, respond, summary, link, advance } = await setup();
  await respond(await offer(link));
  await advance("replace");
  const { activityId } = await alice.mutation(api.activities.log, {
    recordId, submissionId: "another", activity: { type: "Dance", date: "2026-12-19", minutes: 25 },
  });
  const dances = (await summary()).activities.filter((row) => row.type === "Dance");
  expect(dances).toHaveLength(2);
  const original = dances.find((row) => row.id === link.activityId)!;
  const next = dances.find((row) => row.id === activityId)!;
  expect(original.entryLabel).toMatch(/^Entry #\d+$/);
  expect(next.entryLabel).toMatch(/^Entry #\d+$/);
  expect(next.entryLabel).not.toBe(original.entryLabel);
  const replacement = await offer({ ...link, activityId }, "replace");
  expect(replacement.context?.[1]).toContain("Currently linked to " + original.entryLabel);
  expect(replacement.context?.[2]).toContain("Completed · " + next.entryLabel);
  await respond(replacement);
  const after = await summary();
  expect(after.planned.find((row) => row.id === link.plannedId)?.outcome.activityId).toBe(activityId);
  expect(after.activities.filter((row) => row.type === "Dance")).toEqual(dances);
});

test("earlier logs without a number use the same permanent reference in both views", async () => {
  const { t, danceId, summary, offer, link } = await setup();
  await t.run(({ db }) => db.patch("activities", danceId, { entryNumber: undefined }));
  const row = (await summary()).activities.find((entry) => entry.id === danceId)!;
  expect(row.entryLabel).toBe("Entry #" + danceId);
  expect((await offer(link)).context?.at(-1)).toContain(row.entryLabel);
});
