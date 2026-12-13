/** Compare screenshot captures and generate an HTML gallery of local PNG files. */
import fs from "node:fs";
import path from "node:path";
import pixelmatch from "pixelmatch";
import { PNG } from "pngjs";

export type SnapshotStatus =
  | "UNCHANGED"
  | "MODIFIED"
  | "NEW"
  | "DELETED"
  | "RENAMED";

export interface SnapshotResult {
  name: string;
  previousName?: string | null;
  description: string;
  viewport: string;
  theme: "light" | "dark";
  status: SnapshotStatus;
  diffPixels: number;
  diffPercentage: number;
  baselinePath: string | null;
  currentPath: string | null;
  diffPath: string | null;
  beforeImage: string | null;
  afterImage: string | null;
  diffImage: string | null;
  width: number;
  height: number;
  beforeWidth: number;
  afterWidth: number;
}

type SnapshotMetadata = Pick<
  SnapshotResult,
  "name" | "description" | "viewport" | "theme"
>;

/** Pad both screenshots to a common canvas without rescaling their contents. */
function normalizeImage(source: PNG, width: number, height: number): PNG {
  if (source.width === width && source.height === height) return source;
  const target = new PNG({ width, height });
  PNG.bitblt(source, target, 0, 0, source.width, source.height, 0, 0);
  return target;
}

/** Link to an image beside the report, preserving special filename characters. */
function imageUrl(snapshotsDir: string, imagePath: string): string {
  return path
    .relative(snapshotsDir, imagePath)
    .split(path.sep)
    .map(encodeURIComponent)
    .join("/");
}

const MAX_ALLOWED_AA_DIFF_PERCENT = 0.2;
const MIN_REGRESSION_DIFF_PIXELS = 10;

/** Determine whether pixel differences exceed subpixel anti-aliasing jitter. */
function isVisualRegression(
  pixels: number,
  width: number,
  height: number,
): boolean {
  const percentage = (pixels / (width * height)) * 100;
  return (
    percentage > MAX_ALLOWED_AA_DIFF_PERCENT &&
    pixels > MIN_REGRESSION_DIFF_PIXELS
  );
}

/** Check whether two PNG buffers represent visually matching screenshots. */
function screenshotsMatch(leftBuffer: Buffer, rightBuffer: Buffer): boolean {
  if (leftBuffer.equals(rightBuffer)) return true;
  const left = PNG.sync.read(leftBuffer);
  const right = PNG.sync.read(rightBuffer);
  if (left.width !== right.width || left.height !== right.height) return false;
  const diff = new PNG({ width: left.width, height: left.height });
  const pixels = pixelmatch(
    left.data,
    right.data,
    diff.data,
    left.width,
    left.height,
    { threshold: 0.1, alpha: 0.5 },
  );
  return !isVisualRegression(pixels, left.width, left.height);
}

/** Preserve the before image before optionally accepting the current baseline. */
export function recordSnapshot(
  snapshotsDir: string,
  metadata: SnapshotMetadata,
  currentBuffer: Buffer,
  {
    update = false,
    createBaseline = true,
    baselinesDir = path.join(snapshotsDir, "baselines"),
  }: { update?: boolean; createBaseline?: boolean; baselinesDir?: string } = {},
): SnapshotResult {
  const baselinePath = path.join(baselinesDir, `${metadata.name}.png`);
  const alternatePath = path.join(
    baselinesDir,
    "alternates",
    `${metadata.name}.png`,
  );
  const currentPath = path.join(
    snapshotsDir,
    "current",
    `${metadata.name}.png`,
  );
  const beforePath = path.join(snapshotsDir, "before", `${metadata.name}.png`);
  const diffPath = path.join(
    snapshotsDir,
    "diffs",
    `${metadata.name}-diff.png`,
  );
  fs.mkdirSync(baselinesDir, { recursive: true });
  for (const directory of ["current", "before", "diffs"]) {
    fs.mkdirSync(path.join(snapshotsDir, directory), { recursive: true });
  }
  const primaryBuffer = fs.existsSync(baselinePath)
    ? fs.readFileSync(baselinePath)
    : null;
  const alternateBuffer =
    primaryBuffer && fs.existsSync(alternatePath)
      ? fs.readFileSync(alternatePath)
      : null;
  // Keep reviewed variants separate so ordinary screenshots retain one baseline.
  const matchesPrimary = Boolean(
    primaryBuffer &&
    alternateBuffer &&
    screenshotsMatch(primaryBuffer, currentBuffer),
  );
  const matchesAlternate = Boolean(
    alternateBuffer && screenshotsMatch(alternateBuffer, currentBuffer),
  );
  const baselineBuffer =
    matchesAlternate && !matchesPrimary ? alternateBuffer : primaryBuffer;
  const current = PNG.sync.read(currentBuffer);
  const result: SnapshotResult = {
    ...metadata,
    status: baselineBuffer ? "UNCHANGED" : "NEW",
    diffPixels: 0,
    diffPercentage: 0,
    baselinePath: baselineBuffer ? beforePath : null,
    currentPath,
    diffPath: null,
    beforeImage: null,
    afterImage: imageUrl(snapshotsDir, currentPath),
    diffImage: null,
    width: current.width,
    height: current.height,
    beforeWidth: 0,
    afterWidth: current.width,
  };
  if (baselineBuffer) {
    fs.writeFileSync(beforePath, baselineBuffer);
    const baseline = PNG.sync.read(baselineBuffer);
    const width = Math.max(current.width, baseline.width);
    const height = Math.max(current.height, baseline.height);
    const before = normalizeImage(baseline, width, height);
    const after = normalizeImage(current, width, height);
    const diff = new PNG({ width, height });
    const pixels = pixelmatch(
      after.data,
      before.data,
      diff.data,
      width,
      height,
      {
        threshold: 0.1,
        alpha: 0.5,
        diffColor: [255, 0, 80],
      },
    );
    const percentage = (pixels / (width * height)) * 100;
    result.beforeImage = imageUrl(snapshotsDir, beforePath);
    result.width = width;
    result.height = height;
    result.beforeWidth = baseline.width;
    if (
      isVisualRegression(pixels, width, height) ||
      current.width !== baseline.width ||
      current.height !== baseline.height
    ) {
      const diffBuffer = PNG.sync.write(diff);
      fs.writeFileSync(diffPath, diffBuffer);
      result.status = "MODIFIED";
      result.diffPixels = pixels;
      result.diffPercentage = percentage;
      result.diffPath = diffPath;
      result.diffImage = imageUrl(snapshotsDir, diffPath);
    }
  } else {
    fs.rmSync(beforePath, { force: true });
  }
  if (!result.diffPath) fs.rmSync(diffPath, { force: true });
  fs.writeFileSync(currentPath, currentBuffer);
  if (
    (update && !(alternateBuffer && (matchesPrimary || matchesAlternate))) ||
    (!baselineBuffer && createBaseline)
  )
    fs.writeFileSync(baselinePath, currentBuffer);
  // A genuine accepted visual change invalidates the previously reviewed variant.
  if (update && alternateBuffer && !matchesPrimary && !matchesAlternate)
    fs.rmSync(alternatePath);
  return result;
}

/**
 * Detect deleted baselines and pair matching new/deleted captures as renamed.
 */
export function reconcileSnapshotChanges(
  snapshotsDir: string,
  baselinesDir: string,
  results: SnapshotResult[],
  { detectDeleted = true }: { detectDeleted?: boolean } = {},
): SnapshotResult[] {
  if (!detectDeleted || !fs.existsSync(baselinesDir)) return results;

  const capturedNames = new Set(results.map((result) => result.name));
  const orphanedBaselines = fs
    .readdirSync(baselinesDir)
    .filter((file) => file.endsWith(".png"))
    .map((file) => file.slice(0, -4))
    .filter((name) => !capturedNames.has(name))
    .sort();

  if (orphanedBaselines.length === 0) return results;

  fs.mkdirSync(path.join(snapshotsDir, "before"), { recursive: true });
  const reconciled = results.map((result) => ({ ...result }));
  const unmatchedNew = reconciled.filter((result) => result.status === "NEW");
  const deletedResults: SnapshotResult[] = [];

  for (const oldName of orphanedBaselines) {
    const baselineFile = path.join(baselinesDir, `${oldName}.png`);
    const baselineBuffer = fs.readFileSync(baselineFile);
    const beforePath = path.join(snapshotsDir, "before", `${oldName}.png`);
    fs.writeFileSync(beforePath, baselineBuffer);
    const baselinePng = PNG.sync.read(baselineBuffer);

    const matchIndex = unmatchedNew.findIndex(
      (candidate) =>
        candidate.currentPath !== null &&
        fs.existsSync(candidate.currentPath) &&
        screenshotsMatch(
          baselineBuffer,
          fs.readFileSync(candidate.currentPath),
        ),
    );

    if (matchIndex !== -1) {
      const [renamed] = unmatchedNew.splice(matchIndex, 1);
      renamed.status = "RENAMED";
      renamed.previousName = oldName;
      renamed.baselinePath = beforePath;
      renamed.beforeImage = imageUrl(snapshotsDir, beforePath);
      renamed.beforeWidth = baselinePng.width;
      renamed.width = Math.max(renamed.afterWidth, baselinePng.width);
      renamed.height = Math.max(renamed.height, baselinePng.height);
    } else {
      deletedResults.push({
        name: oldName,
        description: "Baseline snapshot no longer has a matching scenario",
        viewport: `${baselinePng.width}x${baselinePng.height}`,
        theme: oldName.endsWith("-dark") ? "dark" : "light",
        status: "DELETED",
        diffPixels: 0,
        diffPercentage: 0,
        baselinePath: beforePath,
        currentPath: null,
        diffPath: null,
        beforeImage: imageUrl(snapshotsDir, beforePath),
        afterImage: null,
        diffImage: null,
        width: baselinePng.width,
        height: baselinePng.height,
        beforeWidth: baselinePng.width,
        afterWidth: 0,
      });
    }
  }

  return [...reconciled, ...deletedResults];
}

/**
 * Remove image files in before/, current/, and diffs/ not referenced by the
 * given results so artifacts only include changed snapshots.
 */
export function pruneSnapshotFiles(
  snapshotsDir: string,
  results: SnapshotResult[],
): void {
  const keep = new Set<string>();
  for (const result of results) {
    for (const filePath of [
      result.baselinePath,
      result.currentPath,
      result.diffPath,
    ]) {
      if (filePath) keep.add(path.resolve(filePath));
    }
  }
  for (const subdir of ["before", "current", "diffs"]) {
    const dir = path.join(snapshotsDir, subdir);
    if (!fs.existsSync(dir)) continue;
    for (const entry of fs.readdirSync(dir)) {
      const fullPath = path.resolve(dir, entry);
      if (!keep.has(fullPath)) {
        fs.rmSync(fullPath, { force: true });
      }
    }
  }
}

/** Generate a local HTML viewer with relative links to the comparison images. */
export function generateHtmlReport(results: SnapshotResult[]): string {
  const template = fs.readFileSync(
    new URL("./snapshot-gallery.html", import.meta.url),
    "utf8",
  );
  const comparisons = results.map(
    ({
      name,
      previousName,
      description,
      viewport,
      theme,
      status,
      diffPercentage,
      beforeImage,
      afterImage,
      diffImage,
      width,
      height,
      beforeWidth,
      afterWidth,
    }) => ({
      name,
      previousName: previousName ?? null,
      description,
      viewport,
      theme,
      status,
      diffPercentage,
      beforeImage,
      afterImage,
      diffImage,
      width,
      height,
      beforeWidth,
      afterWidth,
    }),
  );
  const data = JSON.stringify(comparisons).replace(
    /[<>&\u2028\u2029]/g,
    (character) =>
      `\\u${character.charCodeAt(0).toString(16).padStart(4, "0")}`,
  );
  return template.replace("__SNAPSHOT_DATA__", () => data);
}
