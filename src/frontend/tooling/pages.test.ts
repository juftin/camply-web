// @vitest-environment node
/** Regressions for the nested Pages project and its HTTP proxy contract. */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseJsonc } from "./jsonc.ts";

describe("Pages configuration", () => {
  const config = parseJsonc<Record<string, unknown>>(
    readFileSync(new URL("../wrangler.jsonc", import.meta.url), "utf8"),
  );

  it("finds the project configuration beside its nested Functions", () => {
    expect(config).toMatchObject({
      name: "camply",
      pages_build_output_dir: "dist",
      compatibility_date: "2024-11-11",
    });
  });

  it("shares the Camply Dev API origin across Pages environments", () => {
    expect(config).toMatchObject({
      vars: { CAMPLY_API_ORIGIN: "https://camply.juftin.dev" },
    });
    expect(config).not.toHaveProperty("env.production.vars.CAMPLY_API_ORIGIN");
    expect(config).not.toHaveProperty("env.preview.vars.CAMPLY_API_ORIGIN");
  });
});
