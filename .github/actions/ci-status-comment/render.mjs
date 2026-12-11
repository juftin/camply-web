import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";

import { upsertStickyComment } from "../lib/sticky-comment.mjs";

function readWorkflow(cwd, filename) {
  const path = join(cwd, ".github/workflows", filename);
  if (!existsSync(path)) return null;
  return JSON.parse(
    execFileSync("yq", ["-o=json", ".", path], {
      encoding: "utf8",
      maxBuffer: 16 * 1024 * 1024,
    }),
  );
}

function readJobCatalog(cwd) {
  const descriptions = new Map();
  const skippedJobs = [];
  for (const filename of ["ci-checks.yaml", "mobile-build.yaml", "ci.yaml"]) {
    const workflow = readWorkflow(cwd, filename);
    if (!workflow?.jobs) continue;
    for (const [id, job] of Object.entries(workflow.jobs)) {
      if (id.startsWith("status-")) continue;
      const entries = job.strategy?.matrix?.include ?? [
        { name: job.name ?? id, description: job.env?.CI_DESCRIPTION },
      ];
      for (const entry of entries) {
        const name =
          filename === "mobile-build.yaml"
            ? `mobile / ${entry.name ?? entry.platform}`
            : entry.name;
        if (entry.description) descriptions.set(name, entry.description);
        if (filename === "ci-checks.yaml" || filename === "mobile-build.yaml") {
          skippedJobs.push({
            name,
            status: "completed",
            conclusion: "skipped",
          });
        }
      }
    }
  }
  return { descriptions, skippedJobs };
}

function formatHeading(jobs, stage) {
  const passed = jobs.filter(
    ({ conclusion }) => conclusion === "success",
  ).length;
  const failed = jobs.filter(({ conclusion }) =>
    ["failure", "timed_out"].includes(conclusion),
  ).length;
  const cancelled = jobs.filter(
    ({ conclusion }) => conclusion === "cancelled",
  ).length;
  const pending = jobs.filter(({ status }) => status !== "completed").length;
  if (stage === "skipped") {
    const skipped = jobs.filter(
      ({ conclusion }) => conclusion === "skipped",
    ).length;
    const counts = [];
    if (failed) counts.push(`${failed} failed`);
    if (passed) counts.push(`${passed} passed`);
    if (cancelled) counts.push(`${cancelled} cancelled`);
    if (pending) counts.push(`${pending} running/queued`);
    if (skipped) counts.push(`${skipped} skipped`);
    const icon = failed ? "❌" : pending ? "⏳" : cancelled ? "🚫" : "⏭️";
    return [
      `### ${icon} CI Status — ${counts.join(", ")}`,
      "",
      "Full CI checks skipped because this pull request has the `skip-ci` label.",
    ];
  }
  if (stage === "complete") {
    if (failed)
      return [`### ❌ CI Status — ${failed} failed, ${passed} passed`];
    if (cancelled) {
      return [`### 🚫 CI Status — Cancelled (${passed} passed)`];
    }
    return [`### ✅ CI Status — All ${passed} checks passed`];
  }
  const progress = [`${passed} passed`];
  if (failed) progress.push(`${failed} failed`);
  progress.push(`${pending} running/queued`);
  return [`### ⏳ CI Status — In progress (${progress.join(", ")})`];
}

function formatDuration(startedAt, completedAt) {
  const seconds = (Date.parse(completedAt) - Date.parse(startedAt)) / 1000;
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

const icons = {
  success: "✅",
  failure: "❌",
  timed_out: "❌",
  cancelled: "🚫",
  skipped: "⏭️",
};

function formatRow(job, descriptions) {
  const url = job.details_url ?? job.html_url;
  const label = url ? `[${job.name}](${url})` : job.name;
  const description = descriptions.get(job.name) ?? "—";
  const inProgress = job.status === "in_progress";
  const icon = icons[job.conclusion] ?? (inProgress ? "⏳" : "🕒");
  const status =
    job.conclusion ?? (inProgress ? "in progress" : (job.status ?? "queued"));
  const duration = formatDuration(job.started_at, job.completed_at);
  return `| ${label} | ${description} | ${icon} ${status} | ${duration} |`;
}

export async function renderCiStatusComment({
  github,
  context,
  env = process.env,
  cwd = process.cwd(),
}) {
  const { owner, repo } = context.repo;
  const stage = env.STAGE;
  const { data: run } = await github.rest.actions.getWorkflowRun({
    owner,
    repo,
    run_id: context.runId,
  });
  const checkRuns = await github.paginate(github.rest.checks.listForSuite, {
    owner,
    repo,
    check_suite_id: run.check_suite_id,
    per_page: 100,
  });
  const { descriptions, skippedJobs } = readJobCatalog(cwd);
  const jobs = checkRuns
    .map((job) => ({
      ...job,
      name: job.name.replace(/^full ci checks \/ /, ""),
    }))
    .filter(({ name }) =>
      stage === "skipped"
        ? name === "frontend - cloudflare pages"
        : !name.startsWith("ci - status") && name !== "verification",
    );
  if (stage === "skipped") jobs.push(...skippedJobs);
  jobs.sort((left, right) => left.name.localeCompare(right.name));

  const commitSha = context.payload?.pull_request?.head?.sha || context.sha;
  const runUrl = `${context.serverUrl}/${owner}/${repo}/actions/runs/${context.runId}`;
  const body = [
    ...formatHeading(jobs, stage),
    "",
    "<details>",
    `<summary>Show ${jobs.length} jobs</summary>`,
    "",
    "| Job | Description | Status | Duration |",
    "| :--- | :--- | :--- | ---: |",
    ...jobs.map((job) => formatRow(job, descriptions)),
    "",
    "</details>",
    "",
    `_Commit \`${commitSha.slice(0, 7)}\` · [Workflow run #${context.runNumber}](${runUrl})_`,
    "",
  ].join("\n");
  await upsertStickyComment({
    github,
    context,
    markerId: "camply-ci-status",
    body,
  });
  return body;
}
