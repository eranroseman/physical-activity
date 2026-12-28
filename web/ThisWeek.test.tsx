// @vitest-environment happy-dom
import { act } from "react";
import { getFunctionName } from "convex/server";
import { createRoot } from "react-dom/client";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { api } from "../convex/_generated/api";
import type { Id } from "../convex/_generated/dataModel";
import type { WeekSummary } from "../convex/weekly";
import { ThisWeek, WeekDetails } from "./ThisWeek";

const { useQuery, useMutation } = vi.hoisted(() => ({ useQuery: vi.fn(), useMutation: vi.fn() }));
vi.mock("convex/react", () => ({ useQuery, useMutation }));

const empty: WeekSummary = {
  week: "2026-W51", start: "2026-12-14", end: "2026-12-20", open: true,
  activities: [], planned: [], rescheduled: [], counts: { fulfilled: 0, partial: 0, skipped: 0, unknown: 0 },
  totalActivities: 0, knownMinutes: 0, missingDurations: 0, activeDays: 0,
};
const recordId = "record" as Id<"records">;

test("an empty week shows its empty state", () => {
  const html = renderToStaticMarkup(<WeekDetails summary={empty} />);
  expect(html).toContain("No activity recorded");
});

test("the admitted view refreshes at local midnight and after returning to the tab", async () => {
  const previousActEnvironment = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-21T05:59:59Z"));
  const root = createRoot(document.createElement("div"));
  useQuery.mockReturnValue(empty);

  try {
    await act(async () => root.render(<ThisWeek recordId={recordId} timeZone="America/Chicago" />));
    expect(useQuery).toHaveBeenLastCalledWith(api.weekly.get, { week: "2026-W51", asOf: "2026-12-20" });

    await act(async () => vi.advanceTimersByTime(1000));
    expect(useQuery).toHaveBeenLastCalledWith(api.weekly.get, { week: "2026-W52", asOf: "2026-12-21" });

    vi.setSystemTime(new Date("2026-12-22T06:05:00Z"));
    await act(async () => document.dispatchEvent(new Event("visibilitychange")));
    expect(useQuery).toHaveBeenLastCalledWith(api.weekly.get, { week: "2026-W52", asOf: "2026-12-22" });
  } finally {
    await act(async () => root.unmount());
    vi.useRealTimers();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previousActEnvironment);
  }
});

test("a completed activity opens prefilled editing and can be removed only after confirmation", async () => {
  const previousActEnvironment = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  const activityId = "walk" as Id<"activities">;
  const activity = { type: "Walk", date: "2026-12-20", minutes: 15, intensity: "easy", notes: "Park" };
  const correct = vi.fn().mockResolvedValue({ activityId, version: 4 });
  const remove = vi.fn().mockResolvedValue({ activityId, status: "removed" });
  const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true);
  vi.stubGlobal("confirm", confirm);
  useQuery.mockReturnValue({ ...empty, activities: [{ id: activityId, version: 3, ...activity }] });
  useMutation.mockImplementation((operation) => getFunctionName(operation) === "activities:correct" ? correct : remove);
  const button = (name: string) => Array.from(container.querySelectorAll("button"))
    .find((element) => element.textContent === name)!;
  const input = (name: string) => container.querySelector<HTMLInputElement>(`input[name="${name}"]`)!;
  const expected = { recordId, activityId, expectedVersion: 3 };

  try {
    await act(async () => root.render(<ThisWeek recordId={recordId} timeZone="America/Chicago" />));
    await act(async () => button("Edit").click());
    expect(input("type").value).toBe("Walk");
    expect(input("intensity").value).toBe("easy");
    input("minutes").value = "18";
    await act(async () => button("Save changes").click());
    expect(correct).toHaveBeenCalledWith({ ...expected, activity: { ...activity, minutes: 18 } });
    expect(container.textContent).toContain("Activity updated");

    await act(async () => button("Remove").click());
    expect(remove).not.toHaveBeenCalled();
    await act(async () => button("Remove").click());
    expect(remove).toHaveBeenCalledWith(expected);
    expect(container.textContent).toContain("Activity removed");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    vi.unstubAllGlobals();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previousActEnvironment);
  }
});
