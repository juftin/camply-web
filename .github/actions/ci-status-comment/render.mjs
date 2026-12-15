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
  for (const filename of [
    "ci-checks.yaml",
    "mobile-build.yaml",
    "ci.yaml",
    "release-labels.yaml",
  ]) {
    const workflow = readWorkflow(cwd, filename);
    if (!workflow?.jobs) continue;
    for (const [id, job] of Object.entries(workflow.jobs)) {
      if (id.startsWith("status-") || job.name === "mobile - android release")
        continue;
      const entries = job.strategy?.matrix?.include ?? [
        { name: job.name ?? id, description: job.env?.CI_DESCRIPTION },
      ];
      for (const entry of entries) {
        const name = entry.name;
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
  if (stage === "complete" && pending === 0) {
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
  const pullRequest = context.payload?.pull_request;
  if (!pullRequest) return null;
  const commitSha = pullRequest.head.sha;
  const { data: currentPr } = await github.rest.pulls.get({
    owner,
    repo,
    pull_number: pullRequest.number,
  });
  if (currentPr.head.sha !== commitSha) return null;

  const findRun = async (workflow_id) => {
    const runs = await github.paginate(github.rest.actions.listWorkflowRuns, {
      owner,
      repo,
      workflow_id,
      head_sha: commitSha,
      event: "pull_request",
      per_page: 100,
    });
    return runs
      .filter((run) =>
        run.pull_requests.some((pr) => pr.number === pullRequest.number),
      )
      .sort((left, right) => right.id - left.id)[0];
  };
  const [ciRun, releaseRun] = await Promise.all([
    findRun("ci.yaml"),
    findRun("release-labels.yaml"),
  ]);
  const getChecks = (run) =>
    run
      ? github.paginate(github.rest.checks.listForSuite, {
          owner,
          repo,
          check_suite_id: run.check_suite_id,
          per_page: 100,
        })
      : Promise.resolve([]);
  const [ciChecks, releaseChecks] = await Promise.all([
    getChecks(ciRun),
    getChecks(releaseRun),
  ]);
  const { descriptions, skippedJobs } = readJobCatalog(cwd);
  const stage = currentPr.labels?.some(({ name }) => name === "skip-ci")
    ? "skipped"
    : env.STAGE;
  const jobs = ciChecks
    .map((job) => ({
      ...job,
      name:
        job.name === "verification"
          ? "ci - verification"
          : job.name.replace(/^(?:full ci checks|mobile) \/ /, ""),
    }))
    .filter(({ name }) => name !== "mobile - android release")
    .filter(({ name }) =>
      stage === "skipped"
        ? name === "frontend - cloudflare pages"
        : !name.startsWith("ci - status"),
    );
  if (stage === "skipped") jobs.push(...skippedJobs);
  for (const name of [
    "release - label pull request",
    "release - check pull request",
  ]) {
    const check = releaseChecks.find((job) => job.name === name);
    jobs.push(check ?? { name, status: "queued", conclusion: null });
  }
  if (!ciRun)
    jobs.push({ name: "ci - workflow", status: "queued", conclusion: null });
  const pending = jobs.some(({ status }) => status !== "completed");
  const displayStage =
    stage === "skipped" ? stage : pending ? "running" : "complete";
  jobs.sort((left, right) => left.name.localeCompare(right.name));

  const runUrl = `${context.serverUrl}/${owner}/${repo}/actions/runs/${ciRun?.id ?? context.runId}`;
  const body = [
    ...formatHeading(jobs, displayStage),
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
    `_Commit \`${commitSha.slice(0, 7)}\` · [CI workflow run](${runUrl})_`,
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
