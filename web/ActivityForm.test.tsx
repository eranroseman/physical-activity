// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, test, vi } from "vitest";
import type { Id } from "../convex/_generated/dataModel";
import type { FunctionArgs, FunctionReturnType } from "convex/server";
import type { api } from "../convex/_generated/api";
import { ActivityForm } from "./ActivityForm";

test("uses today in the person's time zone", async () => {
  const previousActEnvironment = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-21T01:30:00Z"));
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  type Log = typeof api.activities.log;
  const save = vi.fn<(input: FunctionArgs<Log>) => Promise<FunctionReturnType<Log>>>()
    .mockRejectedValueOnce(new Error("Lost response"))
    .mockResolvedValueOnce({ activityId: "walk" as Id<"activities">, status: "saved" });

  try {
    await act(async () => root.render(<ActivityForm
      recordId={"record" as Id<"records">} timeZone="America/Chicago" save={save}
    />));
    const date = container.querySelector<HTMLInputElement>('input[name="date"]')!;
    const type = container.querySelector<HTMLInputElement>('input[name="type"]')!;
    const button = container.querySelector<HTMLButtonElement>('button[type="submit"]')!;
    expect(date.value).toBe("2026-12-20");

    type.value = "Walk";
    await act(async () => button.click());
    expect(container.textContent).not.toContain("Activity saved");
    expect(type.value).toBe("Walk");
    expect(save.mock.calls[0][0].activity).toMatchObject({ type: "Walk", minutes: null });
    await act(async () => vi.advanceTimersByTime(86400000));
    expect(date.value).toBe("2026-12-20");
    type.value = "Walk ";
    await act(async () => button.click());
    expect(save.mock.calls[1][0]).toEqual(save.mock.calls[0][0]);
    expect(container.textContent).toContain("Activity saved");
    expect(date.value).toBe("2026-12-21");
    expect(container.querySelector<HTMLInputElement>('input[name="type"]')?.value).toBe("");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    vi.useRealTimers();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previousActEnvironment);
  }
});

test("today follows midnight and zone changes until a date is chosen, then resets after save", async () => {
  const previous = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-21T05:59:59Z"));
  const container = document.body.appendChild(document.createElement("div"));
  const root = createRoot(container);
  const save = vi.fn().mockResolvedValue({ status: "saved" });
  const render = (timeZone: string) => act(async () => root.render(
    <ActivityForm recordId={"record" as Id<"records">} timeZone={timeZone} save={save} />,
  ));
  try {
    await render("America/Chicago");
    const date = container.querySelector<HTMLInputElement>('[name="date"]')!;
    const type = container.querySelector<HTMLInputElement>('[name="type"]')!;
    type.value = "Run";
    expect(date.value).toBe("2026-12-20");
    await act(async () => vi.advanceTimersByTime(1000));
    expect(date.value).toBe("2026-12-21");
    await render("America/Denver");
    expect(date.value).toBe("2026-12-20");
    await act(async () => {
      date.value = "2026-12-15";
      date.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await render("America/Chicago");
    await act(async () => vi.advanceTimersByTime(86400000));
    expect(date.value).toBe("2026-12-15");
    expect(type.value).toBe("Run");
    await act(async () => container.querySelector("button")!.click());
    expect(save.mock.calls[0][0].activity.date).toBe("2026-12-15");
    expect(date.value).toBe("2026-12-22");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    vi.useRealTimers();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previous);
  }
});
