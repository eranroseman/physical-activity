import { useMutation } from "convex/react";
import { useState } from "react";
import { api } from "../convex/_generated/api";
import type { PlannedDraft } from "../convex/domain/outcomes";
import type { PlanChange, ProposalReceipt, ProposalView } from "../convex/proposals";
import type { RecordId } from "../convex/records";

function details({ type, minutes, intensity, date, schedule, localTime, fallback }: Partial<PlannedDraft>) {
  return [
    date === null ? "Day open" : date, localTime, type, minutes && minutes + " min", intensity,
    schedule === "" ? "No schedule" : schedule,
    fallback && `If ${fallback.condition}, ${fallback.type} for ${fallback.minutes} min`,
  ].filter(Boolean).join(" · ");
}

function Change({ change }: { change: PlanChange }) {
  switch (change.kind) {
    case "createWeek":
      return <>
        <p>Create a plan for {change.week}</p>
        <ul>{change.activities.map((item, index) => <li key={index}>{details(item)}</li>)}</ul>
      </>;
    case "addActivity":
      return <p>Add to {change.week} · {details(change.activity)}</p>;
    case "reviseActivity":
      return <p>Update · {details(change.patch)}</p>;
    case "skipActivity":
      return <p>Mark this planned activity as skipped and clear any link. Completed activities stay saved.</p>;
    case "removePlannedActivity":
      return <p>Remove this planned activity and clear any link. Completed activities stay saved.</p>;
    case "linkActivity":
      return <p>Link as {change.basis === "attempt" ? "an attempt" : "a " + change.basis}{change.condition && " for " + change.condition}.
        This replaces any previous link. Completed activities stay saved.</p>;
  }
}

const messages = {
  applied: "Plan updated.",
  declined: "Proposal declined.",
  stale: "The facts changed. Ask Coach Jack for a fresh review.",
  retired: "A newer message closed this proposal.",
};

type Props = { recordId: RecordId; proposal: ProposalView };

export function ProposalCard(props: Props) {
  return <Card key={props.proposal.id} {...props} />;
}

function Card({ recordId, proposal }: Props) {
  const respond = useMutation(api.proposals.respond);
  const [receipt, setReceipt] = useState<ProposalReceipt>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const state = receipt?.state ?? proposal.state;

  async function decide(decision: "accept" | "decline") {
    setBusy(true);
    setFailed(false);
    try {
      setReceipt(await respond({ recordId, proposalId: proposal.id, decision }));
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article aria-label="Proposed plan change">
      <h3>Proposed plan change</h3>
      {proposal.context?.map((line) => <p key={line}>{line}</p>)}
      <Change change={proposal.change} />
      <p>{proposal.reason}</p>
      {state === "pending" ? <>
        <button type="button" disabled={busy} onClick={() => void decide("accept")}>Accept</button>
        <button type="button" disabled={busy} onClick={() => void decide("decline")}>Decline</button>
        {failed && <p role="alert">Couldn’t confirm the decision. Please try again.</p>}
      </> : <p role="status">{messages[state]}</p>}
    </article>
  );
}
