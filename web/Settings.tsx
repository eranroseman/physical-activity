import { useConvex, useMutation, useQuery } from "convex/react";
import { useState } from "react";
import { api } from "../convex/_generated/api";
import type { FunctionReturnType } from "convex/server";
import type { Id } from "../convex/_generated/dataModel";

type RecordInfo = { recordId: Id<"records">; timeZone: string };

const countLabels: Record<string, string> = {
  coachingFacts: "Coaching profiles, reviews and reflections",
  records: "Coaching records",
  activities: "Completed activities",
  weeklyPlans: "Weekly plans",
  plannedActivities: "Planned activities",
};

export function Settings({ record }: { record: RecordInfo | null }) {
  const deletionStatus = useQuery(api.records.deletionStatus, {});
  if (!record && deletionStatus !== "deleting") return null;

  return (
    <section aria-labelledby="settings-heading">
      <h2 id="settings-heading">Settings</h2>
      {deletionStatus === "deleting" && <p role="status">Coaching record deletion in progress…</p>}
      {record && <RecordSettings key={record.recordId} record={record} />}
    </section>
  );
}

function RecordSettings({ record }: { record: RecordInfo }) {
  const convex = useConvex();
  const confirmDeletion = useMutation(api.records.confirmDeletion);
  const [preview, setPreview] = useState<FunctionReturnType<typeof api.records.previewDeletion>>();
  const [notice, setNotice] = useState<"stale" | "previewFailed" | "confirmFailed">();
  const [pending, setPending] = useState(false);

  async function review() {
    setPending(true);
    setNotice(undefined);
    try {
      setPreview(await convex.query(api.records.previewDeletion, { recordId: record.recordId }));
    } catch {
      setNotice("previewFailed");
    } finally {
      setPending(false);
    }
  }

  async function confirm() {
    if (!preview || pending) return;

    setPending(true);
    setNotice(undefined);
    try {
      const result = await confirmDeletion({ recordId: preview.recordId, revision: preview.revision });
      setPreview(undefined);
      if (result === "stale") {
        try {
          setPreview(await convex.query(api.records.previewDeletion, { recordId: record.recordId }));
          setNotice("stale");
        } catch {
          setNotice("previewFailed");
        }
      }
    } catch {
      setNotice("confirmFailed");
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <ReminderSettings record={record} />
      {notice === "previewFailed" && <p role="alert">The deletion preview couldn’t be loaded. Please try again.</p>}
      {preview ? (
        <>
          <h3>Delete your coaching record?</h3>
          <p>Deletion also stops reminders and removes their preferences, postponements and delivery history.</p>
          <dl>
            {Object.entries(preview.counts).map(([table, count]) => (
              <div key={table}><dt>{countLabels[table] ?? table}</dt><dd>{count}</dd></div>
            ))}
          </dl>
          {notice === "stale" && (
            <p role="status">Your record changed. Review the updated counts before confirming.</p>
          )}
          {notice === "confirmFailed" && <p role="alert">Deletion couldn’t be started. Please try again.</p>}
          <button type="button" onClick={confirm} disabled={pending}>Delete coaching record</button>
          <button type="button" disabled={pending} onClick={() => {
            setPreview(undefined);
            setNotice(undefined);
          }}>Cancel</button>
        </>
      ) : (
        <button type="button" onClick={review} disabled={pending}>Review record deletion</button>
      )}
    </>
  );
}

function ReminderSettings({ record }: { record: RecordInfo }) {
  const saved = useQuery(api.reminders.preferences, {});
  const update = useMutation(api.reminders.update);
  const [status, setStatus] = useState<"saving" | "saved" | "failed">();
  if (!saved || saved.recordId !== record.recordId) return <p>Loading reminder preferences…</p>;

  return (
    <form key={JSON.stringify(saved)} onChange={() => setStatus(undefined)} onSubmit={async (event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      setStatus("saving");
      try {
        await update({
          recordId: record.recordId, timeZone: String(data.get("zone")),
          weekly: {
            enabled: data.has("weekly"), weekday: Number(data.get("weekday")), time: String(data.get("time")),
          },
          daily: { enabled: data.has("daily"), fallbackTime: String(data.get("fallback")) || undefined },
        });
        setStatus("saved");
      } catch {
        setStatus("failed");
      }
    }}>
      <fieldset disabled={status === "saving"}>
        <legend>Email reminders</legend>
        <p>Resend sends a link to Coach Jack to your verified email address. Emails omit activity details.</p>
        <label>Time zone
          <input name="zone" defaultValue={saved.timeZone} required list="zones" />
          <datalist id="zones">
            {Intl.supportedValuesOf("timeZone").map((zone) => <option key={zone} value={zone} />)}
          </datalist>
        </label>
        <label><input type="checkbox" name="weekly" defaultChecked={saved.weekly.enabled} /> Weekly check-in</label>
        <label>Day
          <select name="weekday" defaultValue={saved.weekly.weekday}>
            {["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((day, i) =>
              <option key={day} value={i + 1}>{day}</option>)}
          </select>
        </label>
        <label>Check-in time <input type="time" name="time" defaultValue={saved.weekly.time} required /></label>
        <label><input type="checkbox" name="daily" defaultChecked={saved.daily.enabled} /> Planned activities</label>
        <label>Time for activities without a planned time (optional)
          <input type="time" name="fallback" defaultValue={saved.daily.fallbackTime} />
        </label>
        <p>Leave this blank to receive reminders only for activities with a planned date and time.</p>
        <button type="submit">Save reminder preferences</button>
      </fieldset>
      {status === "saved" && <p role="status">Reminder preferences saved.</p>}
      {status === "failed" && <p role="alert">Couldn’t save preferences. Check your time zone and try again.</p>}
    </form>
  );
}
