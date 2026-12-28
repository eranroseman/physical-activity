import { Temporal } from "@js-temporal/polyfill";
import { useMutation, useQuery } from "convex/react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../convex/_generated/api";
import { localDateAt, weekOf } from "../convex/domain/calendar";
import type { Outcome } from "../convex/domain/outcomes";
import type { RecordId } from "../convex/records";
import type { CompletedActivity, WeekSummary } from "../convex/weekly";
import { ActivityForm } from "./ActivityForm";

function useLocalToday(timeZone: string) {
  const [today, setToday] = useState(() => localDateAt(Date.now(), timeZone));
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    function refresh() {
      clearTimeout(timer);
      const now = Temporal.Instant.fromEpochMilliseconds(Date.now()).toZonedDateTimeISO(timeZone);
      setToday(now.toPlainDate().toString());
      const midnight = now.add({ days: 1 }).startOfDay();
      timer = setTimeout(refresh, midnight.epochMilliseconds - now.epochMilliseconds);
    }
    refresh();
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [timeZone]);
  return today;
}

const statusText: Record<Outcome["status"], string> = {
  fulfilled: "Fulfilled", partial: "Partial", skipped: "Skipped", unknown: "Unknown",
};

function outcomeLabel({ status, reason }: Outcome) {
  if (reason === "untimed_attempt") return "Unknown (duration unreported)";
  if (reason === "incompatible_link") return "Unknown (linked activity no longer matches)";
  if (reason === "no_link") return "Unknown (no linked activity)";
  return statusText[status];
}

export function WeekDetails({ summary, actions }: {
  summary: WeekSummary;
  actions?: (activity: CompletedActivity) => ReactNode;
}) {
  const { start, end, open, activities, planned, rescheduled, counts, activeDays, knownMinutes, missingDurations } = summary;
  return (
    <>
      <p>{start} to {end}{open && " · So far"}</p>
      <h3>Plan</h3>
      {planned.length > 0 && (
        <>
          <p>{counts.fulfilled} fulfilled · {counts.partial} partial · {counts.skipped} skipped · {counts.unknown} unknown</p>
          <ul>
            {planned.map((item) => (
              <li key={item.id}>
                {item.date ?? "Day open"} · {item.type} · {item.minutes} min · {item.intensity} · {outcomeLabel(item.outcome)}
                {item.schedule && <div>{item.schedule}</div>}
                {item.localTime && <div>{item.localTime}</div>}
                {item.fallback && (
                  <div>Fallback for {item.fallback.condition} · {item.fallback.type} · {item.fallback.minutes} min</div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {planned.length === 0 && rescheduled.length === 0 && <p>No activities planned</p>}
      {rescheduled.length > 0 && <p>{rescheduled.length} rescheduled to another week</p>}
      <h3>Completed activities</h3>
      {activities.length === 0 ? <p>No activity recorded</p> : (
        <>
          <p>{activities.length} activities · {activeDays} active days · {knownMinutes} known minutes · {missingDurations} missing durations</p>
          <ul>
            {activities.map((activity) => (
              <li key={activity.id}>
                {activity.date} · {activity.type} · {activity.minutes === null ? "Duration unreported" : `${activity.minutes} min`}
                {activity.start && <span> · {activity.start}</span>}
                {activity.intensity && <span> · {activity.intensity}</span>}
                {activity.notes && <div>{activity.notes}</div>}
                {actions?.(activity)}
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

export function ThisWeek({ recordId, timeZone }: { recordId: RecordId; timeZone: string }) {
  const today = useLocalToday(timeZone);
  const summary = useQuery(api.weekly.get, { week: weekOf(today), asOf: today });
  const correct = useMutation(api.activities.correct);
  const remove = useMutation(api.activities.remove);
  const [editing, setEditing] = useState<CompletedActivity>();
  const [mutationPending, setMutationPending] = useState(false);
  const [notice, setNotice] = useState<"updated" | "removed" | "failed">();

  async function confirmRemoval(activity: CompletedActivity) {
    if (mutationPending || !window.confirm(`Remove ${activity.type} on ${activity.date}?`)) return;
    setMutationPending(true);
    setNotice(undefined);
    try {
      await remove({ recordId, activityId: activity.id, expectedVersion: activity.version });
      setEditing((current) => current?.id === activity.id ? undefined : current);
      setNotice("removed");
    } catch {
      setNotice("failed");
    } finally {
      setMutationPending(false);
    }
  }

  return (
    <section aria-labelledby="this-week-heading">
      <h2 id="this-week-heading">This week</h2>
      {summary === undefined ? <p role="status">Loading this week…</p> : (
        <WeekDetails summary={summary} actions={(activity) => (
          <div>
            <button type="button" disabled={mutationPending} onClick={() => {
              setNotice(undefined);
              setEditing(activity);
            }}>Edit</button>
            <button type="button" disabled={mutationPending} onClick={() => void confirmRemoval(activity)}>Remove</button>
          </div>
        )} />
      )}
      {editing && <ActivityForm
        key={editing.id}
        initial={editing}
        disabled={mutationPending}
        cancel={() => setEditing(undefined)}
        correct={async (activity) => {
          setMutationPending(true);
          setNotice(undefined);
          try {
            await correct({ recordId, activityId: editing.id, expectedVersion: editing.version, activity });
            setEditing(undefined);
            setNotice("updated");
          } finally {
            setMutationPending(false);
          }
        }}
      />}
      {notice === "updated" && <p role="status">Activity updated</p>}
      {notice === "removed" && <p role="status">Activity removed</p>}
      {notice === "failed" && <p role="alert">The activity removal couldn’t be confirmed. Please try again.</p>}
    </section>
  );
}
