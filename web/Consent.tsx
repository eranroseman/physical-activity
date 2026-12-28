import { useState, type FormEvent } from "react";

export function Consent({ start }: { start: (timeZone: string) => Promise<unknown> }) {
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const timeZone = new FormData(event.currentTarget).get("timeZone");
    if (pending || typeof timeZone !== "string") return;
    setFailed(false);
    setPending(true);
    try {
      await start(timeZone);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="consent-heading">
      <h2 id="consent-heading">Your private coaching record</h2>
      <p>
        Coach Jack stores your coaching record in hosted Convex storage so you can use it across
        devices. The record can include your coaching answers, completed activities, plans, and
        reminder settings.
      </p>
      <p>
        Coach Jack keeps your conversation history in this browser tab. When you send a message, it
        sends text from the current conversation and only the saved coaching facts needed for that
        reply to Kilo AI Gateway and the inference provider that processes the request.
      </p>
      <p>
        Retention of submitted data depends on Kilo and the selected provider’s policies and
        settings. Some providers retain prompts. See the <a href="https://kilo.ai/privacy">Kilo privacy policy</a>
        {" "}and <a href="https://kilo.ai/providers">provider retention policies</a>.
      </p>
      <p>
        You can delete your saved coaching record in Settings. That removes the stored record
        and its related data from Coach Jack. Copies already sent to Kilo or an inference provider
        remain subject to their retention policies.
      </p>
      <form onSubmit={submit}>
        <label>
          Confirm your time zone
          <input name="timeZone" required defaultValue={Intl.DateTimeFormat().resolvedOptions().timeZone} />
        </label>
        {failed && <p role="alert">The record couldn’t be started. Check your time zone and try again.</p>}
        <button type="submit" disabled={pending}>Start my coaching record</button>
      </form>
    </section>
  );
}
