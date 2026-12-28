// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, test, vi } from "vitest";
import type { RecordId } from "../convex/records";
import App from "./App";
import { getFunctionName } from "convex/server";
import { Coach } from "./Coach";

const send = vi.fn();
const observed = { state: "running", receipts: [] };
const watch = vi.fn((_input: unknown): { receipt: typeof observed | Error } => ({ receipt: { ...observed } }));
const viewer = { status: "admitted" };
const queries = vi.fn((name: string) => {
  if (name === "pilot:viewer") return viewer;
  if (name === "records:current") return { recordId: "r", timeZone: "America/Chicago" };
});
vi.mock("convex/react", () => ({
  useQueries: (input: unknown) => watch(input),
  useAction: () => send,
  useMutation: () => vi.fn(),
  useConvexAuth: () => ({ isAuthenticated: true }),
  useQuery: (query: Parameters<typeof getFunctionName>[0]) => queries(getFunctionName(query)),
}));
vi.mock("@convex-dev/auth/react", () => ({ useAuthActions: () => ({ signOut: vi.fn() }) }));
vi.mock("@convex-dev/auth/methods/google/react", () => ({
  useSignInWithGoogle: () => ({}), useOauth: () => ({}),
}));

test("retry uses the same turn, shows receipts and clears conversation on record change", async () => {
  const previous = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  const render = (id: string) => act(async () => root.render(<Coach recordId={id as RecordId} />));
  send.mockRejectedValueOnce(new Error("sensitive")).mockResolvedValueOnce({
    text: "Recovered.", receipts: [{ activityId: "walk", status: "saved" }],
    proposal: { id: "p", state: "pending", reason: "More daylight", change: { kind: "skipActivity" } },
  });
  try {
    await render("first");
    container.querySelector("textarea")!.value = "I walked";
    const submit = () => act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click());
    await submit();
    expect(container.textContent).not.toContain("sensitive");
    await submit();
    expect(send.mock.calls[1][0]).toEqual(send.mock.calls[0][0]);
    expect(container.textContent).toContain("Recovered.");
    expect(container.textContent).toContain("Activity saved");
    expect(container.textContent).toContain("More daylight");
    await render("second");
    expect(container.textContent).not.toMatch(/I walked|Recovered|More daylight/);
  } finally {
    await act(async () => root.unmount());
    container.remove();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previous);
  }
});

test("weekly data opens on demand, navigation keeps the chat and signing out discards it", async () => {
  const previous = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  const render = () => act(async () => root.render(<App />));
  try {
    await render();
    expect(queries).not.toHaveBeenCalledWith("weekly:get");
    const input = container.querySelector("textarea")!;
    input.value = "private draft";
    const [coach, week] = container.querySelectorAll<HTMLButtonElement>("nav button");
    await act(async () => week.click());
    expect(queries).toHaveBeenCalledWith("weekly:get");
    await act(async () => coach.click());
    expect(container.querySelector("textarea")!.value).toBe("private draft");
    viewer.status = "signedOut";
    await render();
    expect(container.querySelector("textarea")).toBeNull();
    viewer.status = "admitted";
    await render();
    expect(container.querySelector("textarea")!.value).toBe("");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previous);
  }
});

test.each(["complete", "failed", "revoked"])("a running retry follows the same turn until %s", async (state) => {
  const previous = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  const render = () => act(async () => root.render(<Coach recordId={"r" as RecordId} />));
  send.mockReset().mockRejectedValueOnce(new Error("lost"))
    .mockResolvedValueOnce({ pending: true, text: "Pending", receipts: [] })
    .mockResolvedValueOnce({ text: "Recovered.", receipts: [{ activityId: "walk", status: "saved" }],
      proposal: { id: "p", state: "pending", reason: "More daylight", change: { kind: "skipActivity" } } });
  try {
    observed.state = "running";
    await render();
    container.querySelector("textarea")!.value = "I walked";
    const submit = () => act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click());
    await submit();
    await submit();
    const { messages, ...turn } = send.mock.calls[0][0];
    expect(watch).toHaveBeenLastCalledWith({ receipt: { query: expect.anything(), args: turn } });
    expect(send).toHaveBeenCalledTimes(2);
    expect(container.querySelector("textarea")!.disabled).toBe(true);
    if (state === "revoked") {
      watch.mockReturnValueOnce({ receipt: new Error("Private access error") });
      await render();
      expect(send).toHaveBeenCalledTimes(2);
      expect(container.textContent).not.toMatch(/Private access error|More daylight/);
      expect(container.textContent).toContain("Retry");
      return;
    }
    observed.state = state;
    await render();
    expect(send).toHaveBeenCalledTimes(3);
    expect(send.mock.calls[2][0]).toEqual({ ...turn, messages });
    expect(container.textContent).toContain("More daylight");
    expect(container.textContent).toContain("Activity saved");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previous);
  }
});
