import { useRef, useState, type FormEvent } from "react";
import type { FunctionArgs, FunctionReturnType } from "convex/server";
import type { api } from "../convex/_generated/api";
import { localDateAt } from "../convex/domain/calendar";

type LogArgs = FunctionArgs<typeof api.activities.log>;
type LogActivity = (args: LogArgs) => Promise<FunctionReturnType<typeof api.activities.log>>;

type ActivityFormProps = {
  recordId: LogArgs["recordId"];
  timeZone: string;
  save: LogActivity;
};

export function ActivityForm({ recordId, timeZone, save }: ActivityFormProps) {
  const [date] = useState(() => localDateAt(Date.now(), timeZone));
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState<"saved" | "removed" | "failed">();
  const retry = useRef<{ submissionId: string; payload: string } | undefined>(undefined);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;

    const form = event.currentTarget;
    const fields = new FormData(form);
    const minutes = String(fields.get("minutes")).trim();
    const activity = {
      type: String(fields.get("type")).trim(),
      date: String(fields.get("date")),
      minutes: minutes === "" ? null : Number(minutes),
    };
    const payload = JSON.stringify(activity);
    if (retry.current?.payload !== payload) {
      retry.current = { payload, submissionId: crypto.randomUUID() };
    }

    setNotice(undefined);
    setPending(true);
    try {
      const receipt = await save({ recordId, submissionId: retry.current.submissionId, activity });
      retry.current = undefined;
      form.reset();
      setNotice(receipt.status);
    } catch {
      setNotice("failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="activity-form-heading">
      <h2 id="activity-form-heading">Log completed activity</h2>
      <form onSubmit={submit}>
        <fieldset disabled={pending}>
          <label>Activity type <input name="type" required /></label>
          <label>Date <input name="date" type="date" defaultValue={date} required /></label>
          <label>Minutes (optional) <input name="minutes" type="number" min="1" step="1" /></label>
          <button type="submit">{pending ? "Saving…" : "Save activity"}</button>
        </fieldset>
      </form>
      {notice === "saved" && <p role="status">Activity saved</p>}
      {notice === "removed" && <p role="status">This activity was already removed.</p>}
      {notice === "failed" && <p role="alert">The activity save couldn’t be confirmed. Please try again.</p>}
    </section>
  );
}
