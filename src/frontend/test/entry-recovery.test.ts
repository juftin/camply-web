import { afterEach, describe, expect, it, vi } from "vitest";
import entryHtml from "../index.html?raw";

const cleanup: Array<() => void> = [];

function loadEntry() {
  const entryDocument = new DOMParser().parseFromString(entryHtml, "text/html");
  document.body.innerHTML = entryDocument.body.innerHTML;
  const source =
    entryDocument.head.querySelector("script:not([src])")?.textContent;
  const reload = vi.fn();
  const appWindow = new EventTarget();
  Object.assign(appWindow, {
    location: { origin: window.location.origin, reload },
  });
  if (source) new Function("window", "document", source)(appWindow, document);
  const recovery = document.querySelector<HTMLElement>("#camply-load-error");
  const entry = document.querySelector<HTMLScriptElement>(
    "script[type=module]",
  );
  if (!recovery || !entry)
    throw new Error("Recovery and entry script are required");

  // Forward resource events to the isolated window used by the inline script.
  const forward = (event: Event) => {
    const forwarded = new Event("error");
    Object.defineProperty(forwarded, "target", { value: event.target });
    appWindow.dispatchEvent(forwarded);
  };
  document.addEventListener("error", forward, true);
  cleanup.push(() => document.removeEventListener("error", forward, true));
  return { appWindow, entry, recovery, reload };
}

afterEach(() => {
  cleanup.splice(0).forEach((remove) => remove());
  document.body.replaceChildren();
});

describe("web entry recovery", () => {
  it("offers reload when the entry module cannot load", () => {
    const { entry, recovery, reload } = loadEntry();

    expect(recovery.hidden).toBe(true);
    entry.dispatchEvent(new Event("error"));

    expect(recovery.hidden).toBe(false);
    expect(reload).not.toHaveBeenCalled();
    recovery.querySelector("button")?.click();
    expect(reload).toHaveBeenCalledOnce();
  });

  it("offers reload for a lazy chunk failure without swallowing it", () => {
    const { appWindow, recovery, reload } = loadEntry();
    const failure = new Event("vite:preloadError", { cancelable: true });

    appWindow.dispatchEvent(failure);

    expect(recovery.hidden).toBe(false);
    expect(failure.defaultPrevented).toBe(false);
    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores unrelated resource failures", () => {
    const { recovery } = loadEntry();
    const image = document.createElement("img");
    const externalModule = document.createElement("script");
    externalModule.type = "module";
    externalModule.src = "https://example.invalid/module.js";
    document.body.append(image, externalModule);
    image.dispatchEvent(new Event("error"));
    externalModule.dispatchEvent(new Event("error"));

    expect(recovery.hidden).toBe(true);
  });
});
