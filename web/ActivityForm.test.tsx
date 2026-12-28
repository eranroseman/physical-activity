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
    type.value = "Walk ";
    await act(async () => button.click());
    expect(save.mock.calls[1][0]).toEqual(save.mock.calls[0][0]);
    expect(container.textContent).toContain("Activity saved");
    expect(container.querySelector<HTMLInputElement>('input[name="type"]')?.value).toBe("");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    vi.useRealTimers();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previousActEnvironment);
  }
});
