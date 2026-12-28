// @vitest-environment happy-dom
import { getFunctionName } from "convex/server";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, test, vi } from "vitest";
import type { RecordId } from "../convex/records";
import { Settings } from "./Settings";

const record = { recordId: "active" as RecordId, timeZone: "America/Chicago" };
const saved = { ...record, weekly: { enabled: false, weekday: 7, time: "18:00" }, daily: { enabled: false } };
const update = vi.fn();
const query = vi.fn();
const confirmDeletion = vi.fn();
vi.mock("convex/react", () => ({
  useQuery: (query: Parameters<typeof getFunctionName>[0]) =>
    getFunctionName(query) === "reminders:preferences" ? saved : null,
  useMutation: (mutation: Parameters<typeof getFunctionName>[0]) =>
    getFunctionName(mutation) === "records:confirmDeletion" ? confirmDeletion : update,
  useConvex: () => ({ query }),
}));

test("Settings opts in on save and leaves an empty fallback unset", async () => {
  const previous = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  try {
    await act(async () => root.render(<Settings record={record} />));
    const boxes = container.querySelectorAll<HTMLInputElement>('input[type="checkbox"]');
    expect([...boxes].map((box) => box.checked)).toEqual([false, false]);
    await act(async () => boxes[1].click());
    expect(update).not.toHaveBeenCalled();
    await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click());
    expect(update).toHaveBeenCalledWith({ ...saved, daily: { enabled: true } });
    expect(container.textContent).toContain("Reminder preferences saved");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previous);
  }
});

test("stale deletion shows the new scope and waits for fresh confirmation", async () => {
  const previous = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const container = document.body.appendChild(document.createElement("div"));
  const root = createRoot(container);
  const { recordId } = record;
  query.mockResolvedValueOnce({ recordId, revision: 1, counts: { activities: 1 } })
    .mockResolvedValueOnce({ recordId, revision: 2, counts: { activities: 2 } });
  confirmDeletion.mockResolvedValueOnce("stale").mockResolvedValueOnce("deleting");
  const click = (name: string) => act(async () =>
    [...container.querySelectorAll("button")].find((button) => button.textContent === name)!.click());
  try {
    await act(async () => root.render(<Settings record={record} />));
    await click("Review record deletion");
    expect(container.querySelector("dd")?.textContent).toBe("1");
    await click("Delete coaching record");
    expect(confirmDeletion).toHaveBeenCalledExactlyOnceWith({ recordId, revision: 1 });
    expect(container.querySelector("dd")?.textContent).toBe("2");
    expect(container.textContent).toContain("Review the updated counts");
    await click("Delete coaching record");
    expect(confirmDeletion).toHaveBeenLastCalledWith({ recordId, revision: 2 });
    expect(container.querySelector("dd")).toBeNull();
  } finally {
    await act(async () => root.unmount());
    container.remove();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previous);
  }
});
