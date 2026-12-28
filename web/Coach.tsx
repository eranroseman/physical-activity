import { useAction, useQueries } from "convex/react";
import type { FunctionArgs, FunctionReturnType } from "convex/server";
import { useCallback, useEffect, useState } from "react";
import { api } from "../convex/_generated/api";
import type { RecordId } from "../convex/records";
import { ProposalCard } from "./ProposalCard";

type Request = FunctionArgs<typeof api.coach.sendTurn>;
type Reply = FunctionReturnType<typeof api.coach.sendTurn>;

export function Coach({ recordId }: { recordId: RecordId }) {
  return <Conversation key={recordId} recordId={recordId} />;
}

function Conversation({ recordId }: { recordId: RecordId }) {
  const send = useAction(api.coach.sendTurn);
  const [conversationId] = useState(() => crypto.randomUUID());
  const [messages, setMessages] = useState<Request["messages"]>([]);
  const [pending, setPending] = useState(false);
  const [retry, setRetry] = useState<Request>();
  const [reply, setReply] = useState<Reply>();
  const [waiting, setWaiting] = useState<Request>();
  // A reactive query can fail when access is revoked or the record is retired.
  const { receipt } = useQueries(waiting ? {
    receipt: { query: api.coachTurns.receipt, args: { recordId, conversationId, turnId: waiting.turnId } },
  } : {});

  const submit = useCallback(async (request: Request) => {
    setPending(true);
    setRetry(undefined);
    setWaiting(undefined);
    try {
      const response = await send(request);
      if (response.pending) {
        setWaiting(request);
      } else {
        setReply(response);
        setMessages([...request.messages, { role: "assistant", content: response.text }]);
      }
    } catch {
      setRetry(request);
    } finally {
      setPending(false);
    }
  }, [send]);

  useEffect(() => {
    if (!waiting || receipt === undefined || receipt?.state === "running") return;
    if (!receipt || receipt instanceof Error) {
      setWaiting(undefined);
      setRetry(waiting);
    } else {
      // The terminal duplicate returns durable receipts and the current proposal without inference.
      void submit(waiting);
    }
  }, [waiting, receipt, submit]);

  const busy = pending || !!waiting;

  return (
    <section id="coach">
      <h2>Talk to Coach Jack</h2>
      <p>Chat stays in this tab. Saved activities and coaching facts carry over to other devices.</p>
      <div role="log">
        {messages.map((message, index) => <p key={index}>
          <strong>{message.role === "user" ? "You" : "Coach Jack"}</strong> {message.content}
        </p>)}
        {reply?.receipts.map(({ activityId, status }) =>
          <p key={activityId}>{status === "saved" ? "Activity saved." : "Activity removed."}</p>)}
      </div>
      {reply?.proposal && <ProposalCard recordId={recordId} proposal={reply.proposal} />}
      <form onSubmit={async (event) => {
        event.preventDefault();
        if (busy) return;
        const form = event.currentTarget;
        const content = String(new FormData(form).get("message") ?? "").trim();
        if (!retry && !content) return;
        const request: Request = retry ?? {
          recordId, conversationId, turnId: crypto.randomUUID(), messages: [...messages, { role: "user", content }],
        };
        setMessages(request.messages);
        setReply(undefined);
        form.reset();
        await submit(request);
      }}>
        {retry && <p role="alert">No reply received. Retry to check the same request.</p>}
        <label>Message<textarea name="message" required disabled={busy || !!retry} /></label>
        <button type="submit" disabled={busy}>{waiting ? "Waiting for reply…" : pending ? "Sending…" : retry ? "Retry" : "Send"}</button>
        {waiting && <button type="button" onClick={() => {
          setRetry(waiting);
          setWaiting(undefined);
        }}>Stop waiting</button>}
        {retry && <button type="button" onClick={() => setRetry(undefined)}>Continue without retrying</button>}
      </form>
    </section>
  );
}
