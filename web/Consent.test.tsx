// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, test, vi } from "vitest";
import { Consent } from "./Consent";

test("notice precedes the first save", async () => {
  const previousActEnvironment = Reflect.get(globalThis, "IS_REACT_ACT_ENVIRONMENT");
  Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", true);
  const start = vi.fn(async (_timeZone: string) => {});
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);

  try {
    await act(async () => root.render(<Consent start={start} />));
    expect(container.textContent).toContain("Your private coaching record");
    expect(container.textContent).toContain("Convex");
    expect(container.textContent).toContain("Kilo AI Gateway");
    expect(container.textContent).toContain("retention");
    expect(start).not.toHaveBeenCalled();

    const button = container.querySelector("button");
    expect(button?.textContent).toBe("Start my coaching record");
    const input = container.querySelector("input")!;
    input.value = "America/Chicago";
    await act(async () => button!.click());
    expect(start).toHaveBeenCalledExactlyOnceWith("America/Chicago");
  } finally {
    await act(async () => root.unmount());
    container.remove();
    Reflect.set(globalThis, "IS_REACT_ACT_ENVIRONMENT", previousActEnvironment);
  }
});
