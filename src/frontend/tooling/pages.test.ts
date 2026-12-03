// @vitest-environment node
/** Regressions for the nested Pages project and its HTTP proxy contract. */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseJsonc } from "./jsonc.ts";

describe("Pages configuration", () => {
  it("finds the project configuration beside its nested Functions", () => {
    const config = parseJsonc<Record<string, unknown>>(
      readFileSync(new URL("../wrangler.jsonc", import.meta.url), "utf8"),
    );
    expect(config).toMatchObject({
      name: "camply-81r",
      pages_build_output_dir: "dist",
      compatibility_date: "2024-11-11",
    });
  });
});
