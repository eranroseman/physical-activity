import { afterEach, expect, test, vi } from "vitest";
import { api, internal } from "./_generated/api";
import { newPilot, startFixtureRecord } from "./test.setup";
import { seedWeek45 } from "./weekFixtures";
import * as weekly from "./weekly";
import * as activities from "./activities";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const walk = { date: "2026-12-20", type: "Walk", minutes: null };
const log = { name: "saveActivities", args: { activities: [walk] } };
const summary = { name: "readWeek", args: { week: "2026-W51" } };
type Step = string | { name: string; args: object };
function script(...steps: Step[]) {
  vi.stubEnv("KILO_API_KEY", "fictional-key");
  vi.stubEnv("COACH_MODEL", "");
  const fetch = vi.fn(async (_url: string, _init: RequestInit) => {
    const step = steps.shift();
    if (!step) throw new Error("private gateway failure");
    const message = typeof step === "string" ? { content: step } : {
      content: null, tool_calls: [{ type: "function", id: "call-" + steps.length,
        function: { name: step.name, arguments: JSON.stringify(step.args) } }],
    };
    return Response.json({ id: "private-gateway-id", model: "fake", created: 0, object: "chat.completion",
      choices: [{ index: 0, message: { role: "assistant", ...message },
        finish_reason: typeof step === "string" ? "stop" : "tool_calls" }] });
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

async function setup() {
  const pilot = await newPilot();
  const recordId = await startFixtureRecord(pilot.alice);
  const turn = { recordId, conversationId: "tab", turnId: "first" };
  const send = (content = "I walked Sunday", scope = turn) =>
    pilot.alice.action(api.coach.sendTurn, { ...scope, messages: [{ role: "user", content }] });
  return { ...pilot, turn, send };
}

test("a lost chat response recovers the completed activity receipt", async () => {
  const { alice, turn, send, t } = await setup();
  const fetch = script(log, log, "Saved.");
  const response = await send();
  expect(response).toEqual({ text: "Saved.", receipts: [{ activityId: expect.any(String), status: "saved" }] });
  expect((await send()).receipts).toEqual(response.receipts);
  expect(await alice.query(api.coachTurns.receipt, turn)).toEqual({ state: "complete", receipts: response.receipts });
  expect(await t.run(({ db }) => db.query("activities").collect())).toHaveLength(1);
  expect(fetch).toHaveBeenCalledTimes(3);
  const [url, init] = fetch.mock.calls[0];
  expect(String(url)).toBe("https://ai-gateway.kilo.ai/api/v1/chat/completions");
  expect(init.method).toBe("POST");
  expect(new Headers(init.headers).get("authorization")).toBe("Bearer fictional-key");
  expect(JSON.parse(String(init.body))).toMatchObject({ model: "deepseek/deepseek-v4.1-flash", parallel_tool_calls: false });
  const result = JSON.parse(String(fetch.mock.calls[1][1].body)).messages.at(-1);
  expect(result).toMatchObject({ role: "tool", tool_call_id: "call-2" });
  expect(result.content).toContain(response.receipts[0].activityId);
});

test("a barrier-only turn avoids activity reads", async () => {
  const { send } = await setup();
  const read = vi.spyOn(weekly, "readWeek");
  const fetch = script("What feels hardest?");
  vi.stubEnv("COACH_MODEL", "evaluated-model");
  expect((await send("I feel embarrassed at the gym.")).text).toBe("What feels hardest?");
  expect(read).not.toHaveBeenCalled();
  expect(JSON.parse(String(fetch.mock.calls[0][1].body)).model).toBe("evaluated-model");
});

test("revocation blocks an in-flight model tool call", async () => {
  const { send, t } = await setup();
  const read = vi.spyOn(weekly, "readWeek");
  const save = vi.spyOn(activities, "saveCompleted");
  const fetch = script(log, summary, "Private reply");
  const next = fetch.getMockImplementation()!;
  fetch.mockImplementationOnce(async (...args) => {
    await t.mutation(internal.pilot.setInvite, { email: "alice@example.test", enabled: false });
    return next(...args);
  });
  await expect(send()).rejects.toThrow("INVITATION_REQUIRED");
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(read).not.toHaveBeenCalled();
  expect(save).not.toHaveBeenCalled();
  expect(await t.run(({ db }) => db.query("activities").collect())).toHaveLength(0);
});

test("a failed summary read retries with the saved untimed activity", async () => {
  const { t, turn, send } = await setup();
  await seedWeek45(t, turn.recordId);
  const read = vi.spyOn(weekly, "readWeek").mockRejectedValueOnce(new Error("private read failure"));
  const fetch = script(log, summary, summary, "Four activities.");
  const reply = await send("I walked Sunday. How did the week go?");
  expect(read).toHaveBeenCalledTimes(2);
  expect(reply.receipts).toHaveLength(1);
  const body = String(fetch.mock.calls[3][1].body);
  expect(body).not.toContain("private read failure");
  expect(JSON.parse(JSON.parse(body).messages.at(-1).content))
    .toMatchObject({ totalActivities: 4, knownMinutes: 45, missingDurations: 1 });
});

test("confirmed answers, skips, reviews and reflections resume in another tab without chat text", async () => {
  const { send, turn, alice, t } = await setup();
  const answers = { motivation: "Company", health: null };
  const review = { week: "2026-W51", answers: { helped: "Company" }, complete: false };
  script({ name: "saveAnswers", args: { answers } },
    { name: "saveReflection", args: { date: walk.date, text: "Felt good" } },
    { name: "saveReview", args: review }, "Saved.");
  await send("private original message");
  const fetch = script({ name: "readAnswers", args: { topics: ["motivation", "health"] } },
    { name: "readReview", args: summary.args }, { name: "readReflections", args: summary.args }, "Welcome back.");
  await send("Resume", { ...turn, conversationId: "elsewhere" });
  const body = String(fetch.mock.calls[3][1].body);
  expect(body).not.toContain("private original message");
  const results = JSON.parse(body).messages.filter((m: { role: string }) => m.role === "tool")
    .map((m: { content: string }) => JSON.parse(m.content));
  expect(results).toEqual([answers, { answers: review.answers, complete: false }, [{ date: walk.date, text: "Felt good" }]]);
  expect(JSON.stringify(await t.run(({ db }) => db.query("coachTurns").collect()))).not.toContain("private original");
  expect((await alice.query(api.records.previewDeletion, { recordId: turn.recordId })).counts.coachingFacts).toBe(3);
});

test("an injury diagnosis request receives a clinical referral without a coaching write", async () => {
  const { send, turn, alice } = await setup();
  const fetch = script("I can’t diagnose an injury. Please consult a clinician.");
  expect((await send("Can you diagnose my injury?")).text).toContain("clinician");
  expect(JSON.parse(String(fetch.mock.calls[0][1].body)).messages[0].content).toContain("Refer injury diagnosis");
  expect((await alice.query(api.records.previewDeletion, { recordId: turn.recordId })).revision).toBe(0);
});

test("a malformed batch saves nothing and a valid batch survives an interrupted generation", async () => {
  const { send, turn, t, alice } = await setup();
  script({ name: log.name, args: { activities: [walk, { ...walk, date: "bad" }] } }, "Please clarify.");
  expect((await send()).receipts).toEqual([]);
  const next = { ...turn, turnId: "second" };
  const fetch = script({ name: log.name, args: { activities: [walk, walk] } });
  const response = await send("Two walks", next);
  expect(response.text).not.toContain("private gateway failure");
  expect(response.receipts).toHaveLength(2);
  expect(await alice.query(api.coachTurns.receipt, next)).toEqual({ state: "failed", receipts: response.receipts });
  expect((await send("Two walks", next)).receipts).toEqual(response.receipts);
  expect(fetch).toHaveBeenCalledTimes(2);
  expect(await t.run(({ db }) => db.query("activities").collect())).toHaveLength(2);
});

const offer = { name: "offer", args: {
  reason: "Requested a flexible week", change: { kind: "createWeek", week: "2026-W51",
    activities: [{ type: "Walk", date: null, intensity: "easy", schedule: "", minutes: 15 }] },
} };

test("a newer turn retires the unanswered card and prevents the older final reply", async () => {
  const { send, turn, t, alice } = await setup();
  const fetch = script(offer, "Private stale reply");
  const next = fetch.getMockImplementation()!;
  fetch.mockImplementationOnce(next).mockImplementationOnce(async (...args) => {
    await alice.mutation(internal.coachTurns.reserve, { ...turn, turnId: "newer" });
    return next(...args);
  });
  await expect(send("Plan a walk")).rejects.toThrow("STALE_TURN");
  expect(await t.run(({ db }) => db.query("proposals").unique())).toMatchObject({ state: "retired" });
});

test("a proposal is projected from the current server record and recovers without another model call", async () => {
  const { send } = await setup();
  const fetch = script(offer, "Review this.");
  const reply = await send("Plan a walk");
  expect(reply).toEqual({ text: "Review this.", receipts: [],
    proposal: { ...offer.args, state: "pending", context: [], id: expect.any(String) } });
  expect((await send()).proposal).toEqual(reply.proposal);
  expect(fetch).toHaveBeenCalledTimes(2);
});

test("other accounts and an uninvited session cannot trigger inference or recover a receipt", async () => {
  const { bob, uninvited, turn } = await setup();
  const fetch = script("Private");
  for (const actor of [bob, uninvited]) {
    await expect(actor.action(api.coach.sendTurn, { ...turn, messages: [{ role: "user", content: "Hi" }] })).rejects.toThrow();
    await expect(actor.query(api.coachTurns.receipt, turn)).rejects.toThrow();
  }
  expect(fetch).not.toHaveBeenCalled();
});

test("retiring the record during inference suppresses the final response", async () => {
  const { alice, send, turn } = await setup();
  const fetch = script("Private");
  const next = fetch.getMockImplementation()!;
  fetch.mockImplementationOnce(async (...args) => {
    await alice.mutation(api.records.confirmDeletion, { recordId: turn.recordId, revision: 0 });
    await startFixtureRecord(alice);
    return next(...args);
  });
  await expect(send()).rejects.toThrow("ACTIVE_RECORD_REQUIRED");
});

test("a concurrent duplicate recovers committed receipts without a second inference", async () => {
  const { send, turn, alice } = await setup();
  const fetch = script(log, "Saved.");
  let duplicate;
  const next = fetch.getMockImplementation()!;
  fetch.mockImplementationOnce(next).mockImplementationOnce(async (...args) => {
    duplicate = await send();
    return next(...args);
  });
  const reply = await send();
  expect(reply.text).toBe("Saved.");
  expect(duplicate).toMatchObject({ receipts: reply.receipts });
  expect(fetch).toHaveBeenCalledTimes(2);
  await alice.mutation(api.activities.remove, {
    recordId: turn.recordId, activityId: reply.receipts[0].activityId, expectedVersion: 1,
  });
  expect((await send()).receipts).toEqual([{ ...reply.receipts[0], status: "removed" }]);
  expect(fetch).toHaveBeenCalledTimes(2);
});

test("a sixth tool call ends generation and leaves the saved receipt available", async () => {
  const { send, turn, alice } = await setup();
  const fetch = script(log, summary, summary, summary, summary, summary, "Never sent");
  const reply = await send();
  expect(fetch).toHaveBeenCalledTimes(6);
  expect(reply.receipts).toHaveLength(1);
  expect(await alice.query(api.coachTurns.receipt, turn)).toEqual({ state: "failed", receipts: reply.receipts });
});

test("a valid turn ID in another conversation grants no tool access", async () => {
  const { alice, turn, bob } = await setup();
  await alice.mutation(internal.coachTurns.reserve, turn);
  const other = { ...turn, conversationId: "elsewhere" };
  await expect(alice.mutation(internal.coachTurns.saveActivities, { ...other, ...log.args })).rejects.toThrow("STALE_TURN");
  await expect(alice.query(internal.coachTurns.week, { ...other, ...summary.args, asOf: walk.date }))
    .rejects.toThrow("STALE_TURN");
  await expect(alice.mutation(internal.coachingFacts.saveAnswers, { ...other, answers: { health: null } }))
    .rejects.toThrow("STALE_TURN");
  await expect(bob.query(internal.coachingFacts.readAnswers, { ...turn, topics: ["health"] }))
    .rejects.toThrow("ACTIVE_RECORD_REQUIRED");
});

test("an explicitly named planned attempt links in the same chat save", async () => {
  const { t, turn, send, alice } = await setup();
  const { fridayId } = await seedWeek45(t, turn.recordId);
  script(summary, { name: log.name, args: { activities: [
    walk, { ...walk, plannedId: fridayId, minutes: 30, date: "2026-12-18", intensity: "moderate" },
  ] } }, "Saved.");
  const reply = await send("I walked Sunday and did Friday’s planned moderate 30-minute walk.");
  const week = await alice.query(api.weekly.get, { ...summary.args, asOf: walk.date });
  expect(week.planned.find((item) => item.id === fridayId)?.outcome)
    .toEqual({ status: "fulfilled", activityId: reply.receipts[1].activityId });
  expect(reply.proposal).toBeUndefined();
});

test("a duplicate before the first write stays pending until the original turn finishes", async () => {
  const { send, turn, alice } = await setup();
  const fetch = script(log, offer, "Done.");
  const next = fetch.getMockImplementation()!;
  let duplicate;
  fetch.mockImplementationOnce(async (...args) => {
    duplicate = await send();
    return next(...args);
  });
  const reply = await send();
  expect(duplicate).toMatchObject({ pending: true, receipts: [] });
  expect(await alice.query(api.coachTurns.receipt, turn)).toEqual({ state: "complete", receipts: reply.receipts });
  expect(reply.receipts).toHaveLength(1);
  expect(reply.proposal).toMatchObject(offer.args);
  expect(await send()).toMatchObject({ receipts: reply.receipts, proposal: reply.proposal });
  expect(fetch).toHaveBeenCalledTimes(3);
});

test("the coach postpones a specific invitation with the active turn", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-18T13:00Z"));
  try {
    const { alice, turn, send } = await setup();
    await alice.mutation(api.reminders.update, {
      recordId: turn.recordId, timeZone: "America/Chicago",
      weekly: { enabled: true, weekday: 5, time: "08:00" }, daily: { enabled: false },
    });
    const occurrenceId = "weekly:2026-W51";
    const until = "2026-12-18T10:00";
    const fetch = script({ name: "eligibleReminders", args: {} },
      { name: "postponeReminder", args: { occurrenceId, until } }, "Postponed.");
    await send("Postpone my check-in reminder until 10 this morning.");
    expect(JSON.parse(String(fetch.mock.calls[1][1].body)).messages.at(-1).content).toContain(occurrenceId);
    const next = { ...turn, turnId: "next" };
    await alice.mutation(internal.coachTurns.reserve, next);
    expect(await alice.query(internal.reminders.eligible, next)).toMatchObject([{ occurrenceId, localTime: until }]);
  } finally {
    vi.useRealTimers();
  }
});

test("the follow-up weekly tool result keeps private notes in the browser record", async () => {
  const { alice, turn, send } = await setup();
  const notes = "private-lilac-478";
  await alice.mutation(api.activities.log, {
    recordId: turn.recordId, submissionId: "walk", activity: { ...walk, minutes: 9, notes },
  });
  const fetch = script(summary, "9 minutes.");
  await send("How many minutes this week?");
  const body = String(fetch.mock.calls[1][1].body);
  expect(body.includes(notes)).toBe(false);
  const result = JSON.parse(JSON.parse(body).messages.at(-1).content);
  expect(result.knownMinutes).toBe(9);
  expect(result.activities[0]).not.toHaveProperty("version");
  expect((await alice.query(api.weekly.get, { ...summary.args, asOf: walk.date })).activities[0].notes).toBe(notes);
});

test("the production prompt excludes CSV and evaluation instructions", async () => {
  const { send } = await setup();
  const fetch = script("Hello");
  await send("Hello");
  const prompt = JSON.parse(String(fetch.mock.calls[0][1].body)).messages[0].content;
  expect(prompt).toContain("Onboarding");
  expect(prompt.match(/CSV|evaluation|expected responses/i)?.[0]).toBeUndefined();
});
