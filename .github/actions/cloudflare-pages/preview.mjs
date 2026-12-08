import { readFileSync } from "node:fs";

import { upsertStickyComment } from "../lib/sticky-comment.mjs";

const CLOUDFLARE_ICON =
  '<img alt="" src="https://user-images.githubusercontent.com/23264/106598434-9e719e00-654f-11eb-9e59-6167043cfa01.png" width="16">';

export function parseWranglerDeploymentUrl(jsonl) {
  for (const line of jsonl.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const entry = JSON.parse(trimmed);
    if (
      entry.type === "pages-deploy" &&
      entry.version === 1 &&
      typeof entry.url === "string" &&
      entry.url.length > 0
    ) {
      return entry.url;
    }
  }
  throw new Error("Wrangler output did not include a pages-deploy URL");
}

export async function recordPagesPreview({ core, context, env = process.env }) {
  const jsonl = readFileSync(env.WRANGLER_OUTPUT_FILE_PATH, "utf8");
  const deploymentUrl = parseWranglerDeploymentUrl(jsonl);
  const prNumber = context.payload.pull_request.number;
  const branchUrl = `https://pr-${prNumber}.camply-81r.pages.dev/`;
  core.setOutput("deployment-url", deploymentUrl);
  core.setOutput("branch-url", branchUrl);
  await core.summary
    .addRaw(`[Cloudflare Pages preview](${branchUrl})\n`)
    .write();
  return { deploymentUrl, branchUrl };
}

export function formatPagesPreviewComment({
  shortSha,
  logsUrl,
  outcome,
  deploymentUrl = "",
  branchUrl = "",
}) {
  const status =
    outcome === "pending"
      ? "⏳ Preview deployment in progress"
      : outcome === "success"
        ? "✅ Deploy successful!"
        : "🚫 Preview deployment failed";
  const rows = [
    `<tr><td><strong>Latest commit</strong></td><td><code>${shortSha}</code></td></tr>`,
    `<tr><td><strong>Status</strong></td><td>${status}</td></tr>`,
  ];
  if (outcome === "success" && deploymentUrl && branchUrl) {
    rows.push(
      `<tr><td><strong>Preview URL</strong></td><td><a href="${deploymentUrl}">${deploymentUrl}</a></td></tr>`,
      `<tr><td><strong>Branch Preview URL</strong></td><td><a href="${branchUrl}">${branchUrl}</a></td></tr>`,
    );
  }
  return [
    `## Deploying camply with ${CLOUDFLARE_ICON} Cloudflare Pages`,
    "",
    "<table>",
    ...rows,
    "</table>",
    "",
    `[View logs](${logsUrl})`,
    "",
  ].join("\n");
}

export async function upsertPagesPreviewComment({
  github,
  context,
  env = process.env,
}) {
  const { owner, repo } = context.repo;
  const sha = context.payload?.pull_request?.head?.sha || context.sha;
  const logsUrl = `${context.serverUrl}/${owner}/${repo}/actions/runs/${context.runId}/job/${env.CHECK_RUN_ID}`;
  const body = formatPagesPreviewComment({
    shortSha: sha.slice(0, 7),
    logsUrl,
    outcome: env.OUTCOME,
    deploymentUrl: env.DEPLOYMENT_URL,
    branchUrl: env.BRANCH_URL,
  });
  return upsertStickyComment({
    github,
    context,
    markerId: "camply-cloudflare-pages",
    body,
  });
}
