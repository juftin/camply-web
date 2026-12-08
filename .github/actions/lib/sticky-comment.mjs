export async function upsertStickyComment({ github, context, markerId, body }) {
  const issueNumber =
    context.payload?.pull_request?.number ?? context.issue?.number;
  if (!issueNumber) return null;
  const { owner, repo } = context.repo;
  const marker = `<!-- ${markerId} -->`;
  const legacyMarker = `<!-- add-pr-comment:${markerId} -->`;
  const markedBody = `${marker}\n${body}`;
  const comments = await github.paginate(github.rest.issues.listComments, {
    owner,
    repo,
    issue_number: issueNumber,
    per_page: 100,
  });
  const existing = comments.find(
    (comment) =>
      comment.body?.includes(marker) || comment.body?.includes(legacyMarker),
  );
  if (existing) {
    await github.rest.issues.updateComment({
      owner,
      repo,
      comment_id: existing.id,
      body: markedBody,
    });
    return { action: "updated", id: existing.id, body: markedBody };
  }
  const { data } = await github.rest.issues.createComment({
    owner,
    repo,
    issue_number: issueNumber,
    body: markedBody,
  });
  return { action: "created", id: data.id, body: markedBody };
}
