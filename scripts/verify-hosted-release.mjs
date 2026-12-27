import { pathToFileURL } from "node:url";

/**
 * Check the entry document and release files served by one staged deployment.
 */
export async function verifyHostedRelease(baseUrl, revision, request = fetch) {
  if (!/^[0-9a-f]{40}$/.test(revision)) {
    throw new Error("Expected a full Git commit SHA.");
  }
  const base = new URL(baseUrl);
  if (
    base.protocol !== "https:" ||
    base.username ||
    base.password ||
    base.search ||
    base.hash
  ) {
    throw new Error(
      "Expected an HTTPS deployment URL without credentials, query, or fragment.",
    );
  }
  base.pathname = base.pathname.replace(/\/+$/, "") + "/";

  await Promise.all(
    ["", "release.json", "api/release"].map(async (path) => {
      const url = new URL(path, base);
      const response = await request(url, {
        redirect: "error",
        cache: "no-store",
        signal: AbortSignal.timeout(10_000),
      });
      if (!response.ok) {
        throw new Error(
          `${path || "Entry HTML"} returned HTTP ${response.status}.`,
        );
      }
      if (!path) {
        const type = response.headers.get("content-type") ?? "";
        if (type.split(";")[0].trim().toLowerCase() !== "text/html") {
          throw new Error("Expected an HTML entry document.");
        }
        const head = (await response.text()).split("</head>", 1)[0];
        const marker = `<meta name="camply-release-revision" content="${revision}">`;
        if (!head.includes(marker)) {
          throw new Error(
            "Entry HTML does not match the expected release revision.",
          );
        }
        return;
      }
      const manifest = await response.json();
      if (manifest?.revision !== revision) {
        throw new Error(
          `${path} does not match the expected release revision.`,
        );
      }
    }),
  );
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  await verifyHostedRelease(
    process.env.CAMPLY_CANDIDATE_URL,
    process.env.CAMPLY_EXPECTED_REVISION,
  );
  console.log(
    "Hosted frontend and API both match the expected release revision.",
  );
}
