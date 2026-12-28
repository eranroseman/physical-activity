// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, test, vi } from "vitest";
import type { Id } from "../convex/_generated/dataModel";
import type { ProposalView } from "../convex/proposals";
import { ProposalCard } from "./ProposalCard";

const respond = vi.fn();
vi.mock("convex/react", () => ({ useMutation: () => respond }));

test.each(["accept", "decline"] as const)("sends only the stored proposal ID and %s decision", async (decision) => {
  const previous = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const recordId = "record" as Id<"records">;
  const proposal: ProposalView = {
    id: "proposal" as Id<"proposals">, state: "pending", reason: "Fits your schedule",
    change: { kind: "createWeek", week: "2026-W51", activities: [{
      type: "Walk", minutes: 30, date: null, localTime: "07:30", schedule: "Before work",
      intensity: "easy", fallback: { condition: "rain", type: "Dance", minutes: 15 },
    }] },
  };
  const container = document.createElement("div");
  const root = createRoot(container);
  try {
    respond.mockResolvedValueOnce({ proposalId: proposal.id, state: decision === "accept" ? "stale" : "declined" });
    await act(async () => root.render(<ProposalCard recordId={recordId} proposal={proposal} />));
    for (const text of [proposal.reason, "Walk", "2026-W51", "07:30", "Before work", "rain", "Dance", "15"]) {
      expect(container.textContent).toContain(text);
    }
    const button = Array.from(container.querySelectorAll("button")).find((b) => b.textContent?.toLowerCase() === decision)!;
    await act(async () => button.click());
    expect(respond).toHaveBeenLastCalledWith({ recordId, proposalId: proposal.id, decision });
    expect(container.querySelector("button")).toBeNull();
    expect(container.textContent).toMatch(decision === "accept" ? /review/i : /declined/i);
  } finally {
    await act(async () => root.unmount());
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previous);
  }
});
