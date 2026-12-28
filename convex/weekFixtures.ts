import { api } from "./_generated/api";
import type { ActivityDraft } from "./activities";
import type { PlannedDraft } from "./domain/outcomes";
import type { RecordId } from "./records";
import type { newPilot } from "./test.setup";

type FixtureHarness = Awaited<ReturnType<typeof newPilot>>["t"];

export async function seedWeek45(t: FixtureHarness, recordId: RecordId) {
  const record = await t.run(({ db }) => db.get("records", recordId));
  if (!record) throw new Error("Missing fixture record");
  const actor = t.withIdentity({ subject: record.accountId });
  const week = "2026-W51";
  const walk: Omit<PlannedDraft, "date"> = {
    type: "Walk", intensity: "moderate", minutes: 30, schedule: "",
    fallback: { condition: "rain", type: "Indoor walk", minutes: 10 },
  };
  const save = (submissionId: string, activity: ActivityDraft) =>
    actor.mutation(api.activities.log, { recordId, submissionId, activity });
  const [{ activityId: indoorId }, { activityId: walkId }, { activityId: danceId }] = await Promise.all([
    save("week45-indoor", { type: "Indoor walk", date: "2026-12-14", minutes: 10 }),
    save("week45-walk", { type: "Walk", date: "2026-12-16", minutes: 10 }),
    save("week45-dance", { type: "Dance", date: "2026-12-19", minutes: 25 }),
  ]);

  const { mondayId, wednesdayId, fridayId } = await t.run(async ({ db }) => {
    const record = await db.get("records", recordId);
    if (!record) throw new Error("Missing fixture record");
    const planId = await db.insert("weeklyPlans", { recordId, week });
    const plan = (date: string) => db.insert("plannedActivities", {
      recordId, planId, originalWeek: week, effectiveWeek: week, version: 1, state: "active",
      original: { ...walk, date }, effective: { ...walk, date },
    });
    const mondayId = await plan("2026-12-14");
    const wednesdayId = await plan("2026-12-16");
    const fridayId = await plan("2026-12-18");
    await db.insert("activityLinks", {
      recordId, plannedId: mondayId, activityId: indoorId, decision: { basis: "fallback", condition: "rain" },
    });
    await db.insert("activityLinks", {
      recordId, plannedId: wednesdayId, activityId: walkId, decision: { basis: "attempt" },
    });
    await db.insert("weekVersions", { recordId, week, version: 1 });
    await db.patch("records", recordId, {
      revision: record.revision + 1,
      weeklyPlanCount: (record.weeklyPlanCount ?? 0) + 1,
      plannedActivityCount: (record.plannedActivityCount ?? 0) + 3,
    });
    return { mondayId, wednesdayId, fridayId };
  });
  return { mondayId, wednesdayId, fridayId, indoorId, walkId, danceId };
}
