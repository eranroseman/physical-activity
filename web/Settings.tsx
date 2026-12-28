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
      <p>Time zone: {record.timeZone}</p>
      {notice === "previewFailed" && <p role="alert">The deletion preview couldn’t be loaded. Please try again.</p>}
      {preview ? (
        <>
          <h3>Delete your coaching record?</h3>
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
