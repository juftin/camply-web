export async function waitForPagesArtifact({
  github,
  context,
  core,
  env = process.env,
  attempts = 15,
  delayMs = 2000,
  sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
}) {
  const artifactId = Number(env.ARTIFACT_ID || 0);
  const { owner, repo } = context.repo;
  for (let attempt = 0; attempt < attempts; attempt++) {
    try {
      const { data } = await github.rest.actions.listWorkflowRunArtifacts({
        owner,
        repo,
        run_id: context.runId,
        name: "github-pages",
      });
      if (data.artifacts.some((artifact) => artifact.id === artifactId)) {
        return true;
      }
    } catch {
      // Retry transient API errors while the uploaded artifact propagates.
    }
    if (attempt + 1 < attempts) await sleep(delayMs);
  }
  core.warning(
    `Timed out waiting for github-pages artifact ${artifactId} to appear in Actions API; attempting deployment anyway.`,
  );
  return false;
}
