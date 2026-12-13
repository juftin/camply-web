// @vitest-environment node
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { PNG } from "pngjs";
import {
  generateHtmlReport,
  pruneSnapshotFiles,
  reconcileSnapshotChanges,
  recordSnapshot,
} from "./snapshot-report";

const directories: string[] = [];
const scenario = {
  name: "sample",
  description: "Synthetic campsite view",
  viewport: "375x812",
  theme: "light" as const,
};

function image(red: number, width = 20, height = 20): Buffer {
  const png = new PNG({ width, height });
  for (let offset = 0; offset < png.data.length; offset += 4) {
    png.data[offset] = red;
    png.data[offset + 3] = 255;
  }
  return PNG.sync.write(png);
}

function directory(): string {
  const result = fs.mkdtempSync(path.join(os.tmpdir(), "camply-gallery-unit-"));
  directories.push(result);
  return result;
}

afterEach(() => {
  for (const value of directories.splice(0))
    fs.rmSync(value, { recursive: true, force: true });
});

describe("local screenshot reports", () => {
  it("compares and updates tracked baselines outside temporary reports", () => {
    const root = directory();
    const baselinesDir = path.join(directory(), "tracked-baselines");
    const before = image(0);
    const after = image(255);
    recordSnapshot(root, scenario, before, { baselinesDir });
    const result = recordSnapshot(root, scenario, after, {
      baselinesDir,
      update: true,
    });
    expect(result.status).toBe("MODIFIED");
    expect(fs.readFileSync(path.join(baselinesDir, "sample.png"))).toEqual(
      after,
    );
    expect(fs.readFileSync(result.baselinePath!)).toEqual(before);
    expect(fs.existsSync(path.join(root, "baselines"))).toBe(false);
    expect(result.beforeImage).toBe("before/sample.png");
  });

  it("retains the old baseline and comparison after accepting an update", () => {
    const root = directory();
    const before = image(0);
    const after = image(255);
    recordSnapshot(root, scenario, before);
    const result = recordSnapshot(root, scenario, after, { update: true });
    expect(result.status).toBe("MODIFIED");
    expect(result.diffPercentage).toBeGreaterThan(0);
    expect(fs.readFileSync(path.join(root, "baselines/sample.png"))).toEqual(
      after,
    );
    expect(fs.readFileSync(result.baselinePath!)).toEqual(before);
    expect(result.beforeImage).not.toBe(result.afterImage);
    expect(result.diffImage).toBe("diffs/sample-diff.png");
    const html = generateHtmlReport([result]);
    expect(html).toContain(result.beforeImage!);
    expect(html).toContain(result.afterImage);
    expect(html).not.toContain(root);
    expect(result.beforeImage).toBe("before/sample.png");
    expect(result.afterImage).toBe("current/sample.png");
    expect(html).not.toContain("data:image/");
    expect(html).not.toContain(after.toString("base64"));
    expect(html).not.toMatch(/(?:src|href)="https?:/);
  });

  it("identifies new snapshots without pretending there was a before image", () => {
    const result = recordSnapshot(directory(), scenario, image(0));
    expect(result.status).toBe("NEW");
    expect(result.baselinePath).toBeNull();
    expect(result.beforeImage).toBeNull();
    expect(result.diffImage).toBeNull();
  });

  it("keeps unchanged screenshots free of stale diff files", () => {
    const root = directory();
    recordSnapshot(root, scenario, image(0));
    recordSnapshot(root, scenario, image(255));
    const result = recordSnapshot(root, scenario, image(0));
    expect(result.status).toBe("UNCHANGED");
    expect(result.diffPixels).toBe(0);
    expect(result.diffPath).toBeNull();
    expect(fs.existsSync(path.join(root, "diffs/sample-diff.png"))).toBe(false);
  });

  it("accepts either reviewed rendering without accepting a different image", () => {
    const root = directory();
    const baselinesDir = path.join(root, "baselines");
    const primary = image(0);
    const alternate = image(100);
    const changed = image(255);
    recordSnapshot(root, scenario, primary);
    fs.mkdirSync(path.join(baselinesDir, "alternates"));
    fs.writeFileSync(
      path.join(baselinesDir, "alternates/sample.png"),
      alternate,
    );

    expect(recordSnapshot(root, scenario, primary).status).toBe("UNCHANGED");
    const result = recordSnapshot(root, scenario, alternate);
    expect(result.status).toBe("UNCHANGED");
    expect(reconcileSnapshotChanges(root, baselinesDir, [result])).toHaveLength(
      1,
    );
    expect(recordSnapshot(root, scenario, changed).status).toBe("MODIFIED");
  });

  it("keeps alternate renderings on matching updates and removes stale alternatives after a visual change", () => {
    const root = directory();
    const baselinesDir = path.join(root, "baselines");
    const alternatePath = path.join(baselinesDir, "alternates/sample.png");
    const primary = image(0);
    const alternate = image(100);
    recordSnapshot(root, scenario, primary);
    fs.mkdirSync(path.dirname(alternatePath));
    fs.writeFileSync(alternatePath, alternate);

    recordSnapshot(root, scenario, alternate, { update: true });
    expect(fs.readFileSync(path.join(baselinesDir, "sample.png"))).toEqual(
      primary,
    );
    expect(fs.readFileSync(alternatePath)).toEqual(alternate);
    const changed = image(255);
    expect(
      recordSnapshot(root, scenario, changed, { update: true }).status,
    ).toBe("MODIFIED");
    expect(fs.readFileSync(path.join(baselinesDir, "sample.png"))).toEqual(
      changed,
    );
    expect(fs.existsSync(alternatePath)).toBe(false);
  });

  it("does not accept new baselines while rebuilding a report", () => {
    const root = directory();
    const result = recordSnapshot(root, scenario, image(0), {
      createBaseline: false,
    });
    expect(result.status).toBe("NEW");
    expect(fs.existsSync(path.join(root, "baselines/sample.png"))).toBe(false);
  });

  it("aligns changed image sizes without stretching either screenshot", () => {
    const root = directory();
    recordSnapshot(root, scenario, image(0, 20, 20));
    const result = recordSnapshot(root, scenario, image(255, 30, 40));
    expect(result.status).toBe("MODIFIED");
    expect([result.width, result.height]).toEqual([30, 40]);
    expect([result.beforeWidth, result.afterWidth]).toEqual([20, 30]);
    expect(
      PNG.sync.read(fs.readFileSync(path.join(root, result.beforeImage!))),
    ).toMatchObject({ width: 20, height: 20 });
    expect(
      PNG.sync.read(fs.readFileSync(path.join(root, result.afterImage!))),
    ).toMatchObject({ width: 30, height: 40 });
  });

  it("encodes local filenames without turning spaces or hashes into URL syntax", () => {
    const root = directory();
    const metadata = { ...scenario, name: "sample space#view" };
    recordSnapshot(root, metadata, image(0));
    const result = recordSnapshot(root, metadata, image(255));
    expect(result.beforeImage).toBe("before/sample%20space%23view.png");
    expect(result.afterImage).toBe("current/sample%20space%23view.png");
    expect(result.diffImage).toBe("diffs/sample%20space%23view-diff.png");
  });

  it("escapes metadata so it cannot break out of the embedded JSON", () => {
    const result = recordSnapshot(
      directory(),
      { ...scenario, description: '</script><img src=x onerror="alert(1)">' },
      image(0),
    );
    const html = generateHtmlReport([result]);
    expect(html).not.toContain(result.description);
    const embedded = html.match(
      /<script id="snapshot-data" type="application\/json">([\s\S]*?)<\/script>/,
    )![1];
    expect(JSON.parse(embedded)[0].description).toBe(result.description);
  });

  it("detects deleted and renamed snapshots and prunes unchanged image files", () => {
    const root = directory();
    const baselinesDir = path.join(directory(), "baselines");
    fs.mkdirSync(baselinesDir, { recursive: true });
    const unchangedImg = image(10);
    const modifiedBefore = image(20);
    const modifiedAfter = image(220);
    const renamedImg = image(100);
    const deletedImg = image(180);
    const newImg = image(240);

    fs.writeFileSync(path.join(baselinesDir, "unchanged.png"), unchangedImg);
    fs.writeFileSync(path.join(baselinesDir, "modified.png"), modifiedBefore);
    fs.writeFileSync(path.join(baselinesDir, "old-name.png"), renamedImg);
    fs.writeFileSync(path.join(baselinesDir, "removed-dark.png"), deletedImg);

    const results = [
      recordSnapshot(root, { ...scenario, name: "unchanged" }, unchangedImg, {
        baselinesDir,
        createBaseline: false,
      }),
      recordSnapshot(root, { ...scenario, name: "modified" }, modifiedAfter, {
        baselinesDir,
        createBaseline: false,
      }),
      recordSnapshot(root, { ...scenario, name: "new-name" }, renamedImg, {
        baselinesDir,
        createBaseline: false,
      }),
      recordSnapshot(root, { ...scenario, name: "brand-new" }, newImg, {
        baselinesDir,
        createBaseline: false,
      }),
    ];

    const reconciled = reconcileSnapshotChanges(root, baselinesDir, results);
    const byName = new Map(reconciled.map((r) => [r.name, r]));
    expect(byName.get("unchanged")?.status).toBe("UNCHANGED");
    expect(byName.get("modified")?.status).toBe("MODIFIED");
    expect(byName.get("new-name")?.status).toBe("RENAMED");
    expect(byName.get("new-name")?.previousName).toBe("old-name");
    expect(byName.get("new-name")?.beforeImage).toBe("before/old-name.png");
    expect(byName.get("brand-new")?.status).toBe("NEW");
    expect(byName.get("removed-dark")?.status).toBe("DELETED");
    expect(byName.get("removed-dark")?.theme).toBe("dark");
    expect(byName.get("removed-dark")?.afterImage).toBeNull();
    expect(byName.get("removed-dark")?.beforeImage).toBe(
      "before/removed-dark.png",
    );

    const changed = reconciled.filter((r) => r.status !== "UNCHANGED");
    pruneSnapshotFiles(root, changed);
    expect(fs.existsSync(path.join(root, "before/unchanged.png"))).toBe(false);
    expect(fs.existsSync(path.join(root, "current/unchanged.png"))).toBe(false);
    expect(fs.existsSync(path.join(root, "before/modified.png"))).toBe(true);
    expect(fs.existsSync(path.join(root, "current/modified.png"))).toBe(true);
    expect(fs.existsSync(path.join(root, "diffs/modified-diff.png"))).toBe(
      true,
    );
    expect(fs.existsSync(path.join(root, "before/old-name.png"))).toBe(true);
    expect(fs.existsSync(path.join(root, "current/new-name.png"))).toBe(true);
    expect(fs.existsSync(path.join(root, "current/brand-new.png"))).toBe(true);
    expect(fs.existsSync(path.join(root, "before/removed-dark.png"))).toBe(
      true,
    );

    const html = generateHtmlReport(changed);
    const embedded = JSON.parse(
      html.match(
        /<script id="snapshot-data" type="application\/json">([\s\S]*?)<\/script>/,
      )![1],
    );
    expect(embedded.map((item: { status: string }) => item.status)).toEqual([
      "MODIFIED",
      "RENAMED",
      "NEW",
      "DELETED",
    ]);
  });

  it("ignores subpixel anti-aliasing jitter while flagging larger regressions", () => {
    const root = directory();
    const width = 100;
    const height = 100;
    const base = new PNG({ width, height });
    const aaJitter = new PNG({ width, height });
    const regressed = new PNG({ width, height });
    for (let i = 0; i < base.data.length; i += 4) {
      base.data[i + 3] = 255;
      aaJitter.data[i + 3] = 255;
      regressed.data[i + 3] = 255;
    }
    // 15 pixels out of 10,000 (0.15%) simulates narrow-viewport subpixel AA jitter.
    for (let px = 0; px < 15; px++) {
      aaJitter.data[px * 4] = 255;
    }
    // 30 pixels out of 10,000 (0.30%) exceeds the jitter tolerance.
    for (let px = 0; px < 30; px++) {
      regressed.data[px * 4] = 255;
    }

    recordSnapshot(root, scenario, PNG.sync.write(base));
    expect(
      recordSnapshot(root, scenario, PNG.sync.write(aaJitter)).status,
    ).toBe("UNCHANGED");
    expect(
      recordSnapshot(root, scenario, PNG.sync.write(regressed)).status,
    ).toBe("MODIFIED");
  });
});
