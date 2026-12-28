import { useId, useRef, useState, type FormEvent } from "react";
import type { FunctionArgs, FunctionReturnType } from "convex/server";
import type { api } from "../convex/_generated/api";
import { ConvexError } from "convex/values";
import { useLocalToday } from "./useLocalToday";
import type { ActivityDraft } from "../convex/activities";

type LogArgs = FunctionArgs<typeof api.activities.log>;
type LogActivity = (args: LogArgs) => Promise<FunctionReturnType<typeof api.activities.log>>;

type ActivityFormProps =
  | { recordId: LogArgs["recordId"]; timeZone: string; save: LogActivity }
  | { initial: ActivityDraft; correct: (activity: ActivityDraft) => Promise<void>; cancel: () => void; disabled?: boolean };

export function ActivityForm(props: ActivityFormProps) {
  const headingId = useId();
  const initial = "initial" in props ? props.initial : undefined;
  const disabled = "initial" in props && props.disabled;
  const today = useLocalToday("timeZone" in props ? props.timeZone : undefined);
  const [chosenDate, setChosenDate] = useState(initial?.date);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState<"saved" | "removed" | "failed" | "stale">();
  const retry = useRef<{ submissionId: string; payload: string } | undefined>(undefined);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || disabled) return;

    const form = event.currentTarget;
    const fields = new FormData(form);
    const value = (name: string) => String(fields.get(name) ?? "").trim();
    const minutes = value("minutes");
    const activity: ActivityDraft = {
      type: value("type"),
      date: value("date"),
      minutes: minutes === "" ? null : Number(minutes),
      start: value("start") || undefined,
      intensity: value("intensity") || undefined,
      notes: value("notes") || undefined,
    };

    setNotice(undefined);
    setPending(true);
    try {
      if ("correct" in props) {
        await props.correct(activity);
        return;
      }

      // A retry after midnight must still refer to the original submission.
      setChosenDate(activity.date);
      const payload = JSON.stringify(activity);
      if (retry.current?.payload !== payload) {
        retry.current = { payload, submissionId: crypto.randomUUID() };
      }
      const receipt = await props.save({ recordId: props.recordId, submissionId: retry.current.submissionId, activity });
      retry.current = undefined;
      form.reset();
      setChosenDate(undefined);
      setNotice(receipt.status);
    } catch (error) {
      setNotice(error instanceof ConvexError && error.data === "STALE_ACTIVITY" ? "stale" : "failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby={headingId}>
      <h2 id={headingId}>{initial ? "Edit completed activity" : "Log completed activity"}</h2>
      <form onSubmit={submit}>
        <fieldset disabled={pending || disabled}>
          <label>Activity type <input name="type" defaultValue={initial?.type} required /></label>
          <label>Date <input name="date" type="date" value={chosenDate ?? today} required
            onInput={(event) => setChosenDate(event.currentTarget.value)} /></label>
          <label>Minutes (optional) <input name="minutes" type="number" min="1" step="1" defaultValue={initial?.minutes ?? undefined} /></label>
          {initial && (
            <>
              <label>Start (optional) <input name="start" defaultValue={initial.start} /></label>
              <label>Intensity (optional) <input name="intensity" defaultValue={initial.intensity} /></label>
              <label>Notes (optional) <textarea name="notes" defaultValue={initial.notes} /></label>
            </>
          )}
          <button type="submit">{pending ? "Saving…" : initial ? "Save changes" : "Save activity"}</button>
          {"cancel" in props && <button type="button" onClick={props.cancel}>Cancel</button>}
        </fieldset>
      </form>
      {notice === "saved" && <p role="status">Activity saved</p>}
      {notice === "removed" && <p role="status">This activity was already removed.</p>}
      {notice === "stale" && (
        <p role="alert">This activity changed or was removed. Reopen the latest version from the list to review it before saving.</p>
      )}
      {notice === "failed" && <p role="alert">The activity save couldn’t be confirmed. Please try again.</p>}
    </section>
  );
}
