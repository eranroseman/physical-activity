import { ConvexError, v, type Infer } from "convex/values";
import type { ActivityDraft, ActivityId } from "../activities";
import type { Id } from "../_generated/dataModel";
import type { linkDecision } from "../schema";
import { plannedFields } from "../schema";
import { validateLocalDate } from "./calendar";

export const plannedDraftValidator = v.object(plannedFields);
export type PlannedDraft = Infer<typeof plannedDraftValidator>;
export type PlannedId = Id<"plannedActivities">;
export type OutcomeLink = { activityId: ActivityId } & Infer<typeof linkDecision>;
export type CompletedFacts = ActivityDraft & { id: ActivityId };
export type Outcome = {
  status: "fulfilled" | "partial" | "skipped" | "unknown";
  reason?: "no_link" | "untimed_attempt" | "incompatible_link";
  activityId?: ActivityId;
};

export function validatePlannedDraft(draft: PlannedDraft): PlannedDraft {
  const { type, intensity, minutes, date, schedule, localTime, fallback } = draft;
  if (!type.trim() || !intensity.trim() || !Number.isSafeInteger(minutes) || minutes <= 0) {
    throw new ConvexError("INVALID_PLANNED_ACTIVITY");
  }
  if (localTime !== undefined && !/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(localTime)) {
    throw new ConvexError("INVALID_LOCAL_TIME");
  }
  if (fallback && (!fallback.condition.trim() || !fallback.type.trim() ||
    !Number.isSafeInteger(fallback.minutes) || fallback.minutes <= 0)) {
    throw new ConvexError("INVALID_FALLBACK");
  }
  if (date !== null) validateLocalDate(date);
  return draft;
}

function comparisonValue(value: string) {
  return value.trim().toLowerCase();
}

export function substitutionFingerprint(activity: CompletedFacts): string {
  return JSON.stringify([
    activity.id, activity.date, comparisonValue(activity.type), activity.minutes,
    activity.intensity === undefined ? null : comparisonValue(activity.intensity),
    activity.start ?? null,
  ]);
}

export function assessOutcome(
  planned: PlannedDraft & { state?: "active" | "skipped" },
  link: OutcomeLink | null | undefined,
  completed: CompletedFacts | null | undefined,
): Outcome {
  if (planned.state === "skipped") return { status: "skipped" };
  if (!link || !completed) return { status: "unknown", reason: "no_link" };

  const activityId = link.activityId;
  const incompatible: Outcome = { status: "unknown", reason: "incompatible_link", activityId };
  if (completed.id !== activityId) return incompatible;
  if (link.basis === "substitution") {
    return link.fingerprint === substitutionFingerprint(completed)
      ? { status: "fulfilled", activityId }
      : incompatible;
  }

  const type = comparisonValue(completed.type);
  const ordinary = type === comparisonValue(planned.type);
  const fallback = planned.fallback;
  const alternative = fallback && type === comparisonValue(fallback.type);
  if (!ordinary && !alternative) return incompatible;
  if (completed.minutes === null) return { status: "unknown", reason: "untimed_attempt", activityId };

  const agreedFallback = alternative && link.basis === "fallback" && link.condition === fallback.condition;
  const matchingIntensity = completed.intensity === undefined ||
    comparisonValue(completed.intensity) === comparisonValue(planned.intensity);
  const qualifies = agreedFallback
    ? completed.minutes >= fallback.minutes
    : ordinary && matchingIntensity && completed.minutes >= planned.minutes;
  return { status: qualifies ? "fulfilled" : "partial", activityId };
}

export function needsFollowUp(outcome: Outcome): boolean {
  return outcome.reason === "no_link" || outcome.reason === "incompatible_link";
}
