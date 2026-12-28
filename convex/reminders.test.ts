import { afterEach, expect, test, vi } from "vitest";
import { api, internal } from "./_generated/api";
import { newPilot, startFixtureRecord } from "./test.setup";
import { seedWeek45 } from "./weekFixtures";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

const due = "2026-12-18T14:00Z";
async function setup(start = due) {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(start));
  vi.stubEnv("SITE_URL", "https://coach.example.test");
  vi.stubEnv("REMINDER_FROM", "jack@example.test");
  vi.stubEnv("RESEND_API_KEY", "fake");
  const accepted = new Set<string>();
  const mail = vi.fn(async (_url: string, request: RequestInit) => {
    accepted.add(new Headers(request.headers).get("Idempotency-Key")!);
    return Response.json({ id: "fake-id" });
  });
  vi.stubGlobal("fetch", mail);
  const { t, alice, bob } = await newPilot();
  const recordId = await startFixtureRecord(alice);
  const { fridayId } = await seedWeek45(t, recordId);
  const settings = {
    recordId, timeZone: "America/Chicago", weekly: { enabled: true, weekday: 5, time: "08:00" },
    daily: { enabled: true, fallbackTime: "08:00" },
  };
  const update = (args = settings) => alice.mutation(api.reminders.update, args);
  const claim = () => t.mutation(internal.reminders.dispatchDue, { now: Date.now() });
  const finish = () => t.finishAllScheduledFunctions(vi.runAllTimers);
  async function tick(at = due) {
    vi.setSystemTime(new Date(at));
    await claim();
    await finish();
  }
  const deliveries = () => t.run(({ db }) => db.query("reminderDeliveries").collect());
  const turn = { recordId, turnId: "1", conversationId: "tab" };
  await alice.mutation(internal.coachTurns.reserve, turn);
  return { t, alice, bob, turn, recordId, fridayId, settings, update, tick, claim, finish, mail, deliveries, accepted };
}

test("one email covers the invitations still due", async () => {
  const { tick, mail, update, deliveries, claim, finish, alice } = await setup();
  await tick();
  expect(mail).not.toHaveBeenCalled();
  expect(await alice.query(api.reminders.preferences)).toMatchObject({
    weekly: { enabled: false, weekday: 7, time: "18:00" }, daily: { enabled: false },
  });
  await update();
  await Promise.all([claim(), claim()]);
  await finish();
  await tick();
  expect(mail).toHaveBeenCalledTimes(1);
  expect((await deliveries())[0].slots).toHaveLength(2);
  expect(mail.mock.calls[0][1].body).not.toContain("Walk");
});

test.each(["move", "complete"])("only weekly remains after %s", async (change) => {
  const { alice, turn, fridayId, recordId, update, claim, finish, deliveries } = await setup();
  await update();
  await claim();
  if (change === "move") {
    const { id } = await alice.mutation(internal.proposals.offer, {
      ...turn, reason: "Move", change: { kind: "reviseActivity", plannedId: fridayId, patch: { date: "2026-12-19" } },
    });
    await alice.mutation(api.proposals.respond, { recordId, proposalId: id, decision: "accept" });
  } else {
    await alice.mutation(api.activities.log, { recordId, plannedId: fridayId, submissionId: "done",
      activity: { type: "Walk", minutes: 30, date: "2026-12-18" } });
  }
  await finish();
  expect(await deliveries()).toMatchObject([{ slots: ["weekly:2026-W51"], status: "sent" }]);
});

test.each(["disable", "revoke", "delete"])("recheck before sending after %s", async (change) => {
  const { t, alice, recordId, update, settings, claim, finish, mail, deliveries } = await setup();
  await update();
  await claim();
  if (change === "disable") {
    await update({ ...settings, weekly: { ...settings.weekly, enabled: false }, daily: { ...settings.daily, enabled: false } });
  } else if (change === "revoke") {
    await t.mutation(internal.pilot.setInvite, { email: "alice@example.test", enabled: false });
  } else {
    const { revision } = await alice.query(api.records.previewDeletion, { recordId });
    await alice.mutation(api.records.confirmDeletion, { recordId, revision });
  }
  await finish();
  expect(mail).not.toHaveBeenCalled();
  if (change === "delete") expect(await deliveries()).toEqual([]);
});

test("postponement survives midnight and a finished check-in suppresses weekly", async () => {
  const { alice, turn, update, tick, mail } = await setup();
  await update();
  await alice.mutation(internal.coachingFacts.saveReview, { ...turn, week: "2026-W51", answers: {}, complete: true });
  const [slot] = await alice.query(internal.reminders.eligible, turn);
  await alice.mutation(internal.reminders.postpone, { ...turn, occurrenceId: slot.occurrenceId, until: "2026-12-19T09:00" });
  await tick();
  await tick("2026-12-19T14:59Z");
  expect(mail).not.toHaveBeenCalled();
  await tick("2026-12-19T15:00Z");
  expect(mail).toHaveBeenCalledTimes(1);
});

test("an ambiguous retry cannot duplicate a delivery", async () => {
  const { mail, accepted, update, tick, deliveries } = await setup();
  const send = mail.getMockImplementation()!;
  mail.mockImplementation(async (...args) => { await send(...args); throw new Error("lost"); });
  await update();
  await tick();
  vi.stubEnv("SITE_URL", "https://changed.example.test");
  await tick("2026-12-18T14:10Z");
  expect(mail).toHaveBeenCalledTimes(2);
  const [[, first], [, second]] = mail.mock.calls;
  expect(second.body).toBe(first.body);
  expect(second.headers).toEqual(first.headers);
  expect(accepted.size).toBe(1);
  expect([...accepted][0]).toBeTruthy();
  await tick("2026-12-19T14:00Z");
  expect(mail).toHaveBeenCalledTimes(2);
  expect(await deliveries()).toMatchObject([{ status: "uncertain" }]);
});

test.each([
  ["2026-03-08T08:30Z", "02:30"], ["2026-11-01T06:30Z", "01:30"],
])("local clock changes yield one occurrence at %s", async (at, time) => {
  const before = new Date(Date.parse(at) - 60000).toISOString();
  const { settings, update, tick, mail } = await setup(before);
  await update({ ...settings, weekly: { enabled: true, weekday: 7, time } });
  await tick(before);
  expect(mail).not.toHaveBeenCalled();
  await tick(at);
  expect(mail).toHaveBeenCalledTimes(1);
  await tick(new Date(Date.parse(at) + 3600000).toISOString());
  expect(mail).toHaveBeenCalledTimes(1);
});

test("preferences and postponements require this record and the current running turn", async () => {
  const { alice, bob, settings, turn, update } = await setup();
  await startFixtureRecord(bob);
  await expect(bob.mutation(api.reminders.update, settings)).rejects.toThrow("ACTIVE_RECORD_REQUIRED");
  await expect(update({ ...settings, daily: { enabled: true, fallbackTime: "24:60" } })).rejects.toThrow();
  await expect(update({ ...settings, timeZone: "+01:00" })).rejects.toThrow();
  await update();
  const [slot] = await alice.query(internal.reminders.eligible, turn);
  const args = { ...turn, occurrenceId: slot.occurrenceId, until: "2026-12-18T09:00" };
  await expect(bob.mutation(internal.reminders.postpone, args)).rejects.toThrow();
  await expect(alice.mutation(internal.reminders.postpone, { ...args, conversationId: "other" })).rejects.toThrow();
  await alice.mutation(internal.coachTurns.reserve, { ...turn, turnId: "new" });
  await expect(alice.mutation(internal.reminders.postpone, args)).rejects.toThrow();
});

test("explicit times override fallback and edits cannot rearm accepted occasions", async () => {
  const { alice, turn, settings, update, tick, mail, fridayId } = await setup();
  await update({ ...settings, weekly: { ...settings.weekly, enabled: false } });
  async function revise(localTime: string) {
    const { id } = await alice.mutation(internal.proposals.offer, {
      ...turn, reason: "Adjust", change: { kind: "reviseActivity", plannedId: fridayId, patch: { localTime } },
    });
    await alice.mutation(api.proposals.respond, { recordId: turn.recordId, proposalId: id, decision: "accept" });
  }
  const [slot] = await alice.query(internal.reminders.eligible, turn);
  await alice.mutation(internal.reminders.postpone, {
    ...turn, occurrenceId: slot.occurrenceId, until: "2026-12-18T09:00",
  });
  await revise("11:00");
  await tick();
  expect(mail).not.toHaveBeenCalled();
  await tick("2026-12-18T15:00Z");
  expect(mail).not.toHaveBeenCalled();
  await tick("2026-12-18T17:00Z");
  expect(mail).toHaveBeenCalledTimes(1);
  turn.turnId = "next";
  await alice.mutation(internal.coachTurns.reserve, turn);
  await revise("12:00");
  await tick("2026-12-18T18:00Z");
  expect(mail).toHaveBeenCalledTimes(1);
});

test.each(["recipient", "coverage", "deadline"])("ambiguous sends retire on changed %s", async (reason) => {
  const { t, alice, recordId, update, settings, mail, tick, deliveries, turn } = await setup();
  mail.mockRejectedValue(new Error("private provider error"));
  await update({ ...settings, daily: { ...settings.daily, enabled: reason !== "deadline" } });
  const occurrenceId = "weekly:2026-W51";
  await tick();
  await expect(alice.mutation(internal.reminders.postpone, {
    ...turn, occurrenceId, until: "2026-12-18T11:00",
  })).rejects.toThrow();
  if (reason === "recipient") {
    await t.run(async ({ db }) => {
      const record = await db.get("records", recordId);
      await db.patch("users", record!.accountId, { verifiedEmail: "new@example.test" });
    });
    await t.mutation(internal.pilot.setInvite, { email: "new@example.test", enabled: true });
  }
  if (reason === "coverage") await update({ ...settings, daily: { ...settings.daily, enabled: false } });
  await tick(reason === "deadline" ? "2026-12-19T14:00Z" : "2026-12-18T14:10Z");
  expect(mail).toHaveBeenCalledTimes(1);
  const [delivery] = await deliveries();
  expect(delivery.status).toBe("uncertain");
  expect(delivery.request).toBeUndefined();
  expect(JSON.stringify(delivery)).not.toContain("private provider error");
});

test("a crashed first attempt recovers with its reserved request and purges with the record", async () => {
  const { t, alice, recordId, update, mail, tick, deliveries, finish } = await setup();
  await update();
  const reservation = await t.mutation(internal.reminders.prepare, { recordId });
  await tick("2026-12-18T14:10Z");
  expect(mail).toHaveBeenCalledTimes(1);
  expect(mail.mock.calls[0][1].body).toBe(reservation!.request.body);
  expect(await deliveries()).toMatchObject([{ status: "sent", attempts: 2 }]);
  const { revision } = await alice.query(api.records.previewDeletion, { recordId });
  await alice.mutation(api.records.confirmDeletion, { recordId, revision });
  await finish();
  expect(await deliveries()).toEqual([]);
  expect(await t.run(({ db }) => db.query("reminderSlots").collect())).toEqual([]);
});

test("future daily postponements cannot hide a due check-in from an older week", async () => {
  const { t, fridayId, settings, update, tick, mail, deliveries } = await setup("2026-11-27T14:00Z");
  await update({ ...settings, daily: { enabled: true, fallbackTime: "23:00" } });
  await t.run(async ({ db }) => {
    const plan = (await db.get("plannedActivities", fridayId))!;
    const { recordId, planId, original, originalWeek, effective, effectiveWeek, version, state } = plan;
    for (let i = 0; i < 100; i++) {
      const plannedId = await db.insert("plannedActivities", {
        recordId, planId, original, originalWeek, effective, effectiveWeek, version, state,
      });
      await db.insert("reminderSlots", {
        recordId, plannedId, date: "2026-12-18", occurrenceId: `daily:${plannedId}:2026-12-18`,
        until: "2026-12-19T10:00", postponedEnd: "2026-12-19",
      });
    }
    await db.insert("reminderSlots", {
      recordId, date: "2026-11-27", occurrenceId: "weekly:2026-W48",
      until: "2026-12-18T07:00", postponedEnd: "2026-12-25",
    });
    await db.insert("reviews", { recordId, week: "2026-W50", answers: {}, complete: true });
  });
  await tick("2026-12-18T13:00Z");
  expect(mail).toHaveBeenCalledTimes(1);
  expect(await deliveries()).toMatchObject([{ slots: ["weekly:2026-W48"], status: "sent" }]);
});

test("a postponed weekly slot expires at the next configured check-in", async () => {
  const { alice, turn, update, settings, tick, deliveries } = await setup("2026-12-21T00:00Z");
  await update({ ...settings, weekly: { enabled: true, weekday: 7, time: "18:00" } });
  await alice.mutation(internal.reminders.postpone, {
    ...turn, occurrenceId: "weekly:2026-W51", until: "2026-12-21T09:00",
  });
  await tick("2026-12-28T00:00Z");
  expect(await deliveries()).toMatchObject([{ slots: ["weekly:2026-W52"], status: "sent" }]);
});

test("a distant postponement follows current local time and ends at the updated same-day slot", async () => {
  const { alice, turn, update, settings, tick, deliveries, mail } = await setup("2026-12-07T00:00Z");
  await update({ ...settings, weekly: { enabled: true, weekday: 7, time: "18:00" } });
  await alice.mutation(internal.reminders.postpone, {
    ...turn, occurrenceId: "weekly:2026-W49", until: "2026-12-21T09:00",
  });
  await alice.mutation(internal.coachingFacts.saveReview, { ...turn, week: "2026-W51", answers: {}, complete: true });
  await update({ ...settings, timeZone: "America/Los_Angeles", weekly: { enabled: true, weekday: 1, time: "10:00" } });
  await tick("2026-12-21T16:59Z");
  expect(mail).not.toHaveBeenCalled();
  await tick("2026-12-21T17:00Z");
  expect(await deliveries()).toMatchObject([{
    slots: ["weekly:2026-W49"], deadline: Date.parse("2026-12-21T18:00Z"),
  }]);
});

test.each(["expired", "deleting"])("late provider acceptance when the delivery is %s", async (state) => {
  const { t, alice, recordId, update, tick, deliveries, mail } = await setup();
  await update();
  let release!: (response: Response) => void;
  const response = new Promise<Response>((resolve) => { release = resolve; });
  let started!: () => void;
  const submitted = new Promise<void>((resolve) => { started = resolve; });
  mail.mockImplementationOnce(() => { started(); return response; });
  const inflight = t.action(internal.reminderDelivery.deliver, { recordId });
  await submitted;
  if (state === "expired") {
    await tick("2026-12-19T14:00Z");
    expect(await deliveries()).toMatchObject([{ status: "uncertain" }]);
  } else {
    const { revision } = await alice.query(api.records.previewDeletion, { recordId });
    await alice.mutation(api.records.confirmDeletion, { recordId, revision });
  }
  release(Response.json({ id: "late-acceptance" }));
  await inflight;
  expect(mail).toHaveBeenCalledTimes(1);
  const [row] = await deliveries();
  if (state === "expired") {
    expect(row).toMatchObject({ status: "sent", providerId: "late-acceptance" });
    expect(row.retryAt).toBeUndefined();
  } else {
    expect(row.status).toBe("pending");
    expect(row.providerId).toBeUndefined();
  }
});
