import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  cpSync,
  globSync,
  mkdtempSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

import { renderCiStatusComment } from "../.github/actions/ci-status-comment/render.mjs";
import {
  formatPagesPreviewComment,
  parseWranglerDeploymentUrl,
  upsertPagesPreviewComment,
} from "../.github/actions/cloudflare-pages/preview.mjs";
import { waitForPagesArtifact } from "../.github/actions/github-pages/wait-artifact.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));

function fixture(t, { sources = false } = {}) {
  const directory = mkdtempSync(join(tmpdir(), "camply-release-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const files = [
    "Taskfile.yaml",
    "tasks/python.yaml",
    "tasks/frontend.yaml",
    "tasks/mobile.yaml",
    "tasks/docs.yaml",
    "tasks/compose.yaml",
    "tasks/helm.yaml",
    "tasks/release.yaml",
    "tasks/standalone.yaml",
    "pyproject.toml",
    "uv.lock",
    "package.json",
    "docker-compose.yaml",
    "deploy/docker-bake.release.hcl",
    ".python-version",
    "README.md",
    "LICENSE",
  ];
  for (const file of files) {
    mkdirSync(dirname(join(directory, file)), { recursive: true });
    cpSync(join(root, file), join(directory, file));
  }
  if (sources) {
    for (const file of [
      "src/camply",
      "src/frontend",
      "src/hatchling",
      "docs",
      "pnpm-lock.yaml",
      "pnpm-workspace.yaml",
    ]) {
      cpSync(join(root, file), join(directory, file), { recursive: true });
    }
  }
  return directory;
}

function task(directory, args, env = {}) {
  return spawnSync("task", args, {
    cwd: directory,
    encoding: "utf8",
    env: {
      ...process.env,
      CI: "",
      RELEASE_VERSION: "",
      DOCKER_HOST: "unix:///camply-release-tests-no-daemon.sock",
      DOCKER_CONTEXT: "",
      BUILDX_BUILDER: "",
      UV_OFFLINE: "0",
      UV_PYTHON: "3.15",
      ...env,
    },
  });
}

test("release preparation stamps both applications and keeps the lock usable", (t) => {
  const directory = fixture(t);
  const result = task(directory, ["release:prepare"], {
    RELEASE_VERSION: "2.3.4",
    UV_CACHE_DIR: join(directory, "uv-cache"),
  });
  assert.equal(result.status, 0, result.stderr);
  assert.match(
    readFileSync(join(directory, "pyproject.toml"), "utf8"),
    /version = "2\.3\.4"/,
  );
  const lock = readFileSync(join(directory, "uv.lock"), "utf8");
  assert.ok(lock.includes('name = "camply-web"\nversion = "2.3.4"'));
  for (const name of [
    "camply-backend",
    "backend",
    "db",
    "providers",
    "worker",
  ]) {
    assert.ok(!lock.includes(`name = "${name}"\nversion = "2.3.4"`));
  }
  const frontend = JSON.parse(
    readFileSync(join(directory, "package.json"), "utf8"),
  );
  assert.equal(frontend.version, "2.3.4");
  const check = spawnSync("uv", ["lock", "--check", "--offline"], {
    cwd: directory,
    encoding: "utf8",
    env: {
      ...process.env,
      UV_CACHE_DIR: join(directory, "uv-cache"),
      UV_PYTHON: "3.15",
    },
  });
  assert.equal(check.status, 0, check.stderr);
});

test("one wheel and sdist contain stamped metadata and support standalone rebuilding", (t) => {
  const directory = fixture(t, { sources: true });
  const prepared = task(directory, ["release:prepare"], {
    RELEASE_VERSION: "2.3.4",
  });
  assert.equal(prepared.status, 0, prepared.stderr);
  mkdirSync(join(directory, "dist"));
  writeFileSync(join(directory, "dist/stale-0.0.1.tar.gz"), "stale build");
  writeFileSync(
    join(directory, "dist/stale-0.0.1-py3-none-any.whl"),
    "stale wheel",
  );
  const built = task(directory, ["dist"]);
  assert.equal(built.status, 0, built.stderr);
  const artifacts = readdirSync(join(directory, "dist")).filter(
    (file) => file.endsWith(".tar.gz") || file.endsWith(".whl"),
  );
  assert.deepEqual(artifacts.sort(), [
    "camply_web-2.3.4-py3-none-any.whl",
    "camply_web-2.3.4.tar.gz",
  ]);
  const archive = join(directory, "dist/camply_web-2.3.4.tar.gz");
  const metadata = spawnSync(
    "tar",
    ["-xOf", archive, "camply_web-2.3.4/PKG-INFO"],
    {
      encoding: "utf8",
    },
  );
  assert.equal(metadata.status, 0, metadata.stderr);
  assert.match(metadata.stdout, /^Name: camply-web$/m);
  assert.match(metadata.stdout, /^Version: 2\.3\.4$/m);
  assert.match(metadata.stdout, /^Requires-Python: >=3\.11$/m);
  const extras = [...metadata.stdout.matchAll(/^Provides-Extra: (.+)$/gm)].map(
    (match) => match[1],
  );
  assert.deepEqual(extras.sort(), [
    "distributed",
    "postgres",
    "push-bridge",
    "sentry",
    "server",
  ]);
  for (const [dependency, extra] of [
    ["fastapi", "server"],
    ["celery", "distributed"],
    ["psycopg", "postgres"],
    ["firebase-admin", "push-bridge"],
    ["sentry-sdk", "sentry"],
  ]) {
    const requirement = metadata.stdout
      .split("\n")
      .find((line) => line.startsWith(`Requires-Dist: ${dependency}`));
    assert.ok(requirement?.includes(`extra == '${extra}'`), requirement);
  }
  const contents = spawnSync("tar", ["-tzf", archive], { encoding: "utf8" });
  assert.equal(contents.status, 0, contents.stderr);
  for (const file of [
    "LICENSE",
    "README.md",
    "src/camply/__init__.py",
    "src/camply/py.typed",
    "src/camply/db/migrations/env.py",
    "src/camply/db/migrations/script.py.mako",
    "src/camply/server/gunicorn.py",
    "src/camply/server/static/index.html",
    "src/frontend/index.html",
    "build/frontend-manifest.json",
  ]) {
    assert.ok(contents.stdout.includes(`camply_web-2.3.4/${file}`), file);
  }
  const rebuild = mkdtempSync(join(tmpdir(), "camply-sdist-rebuild-"));
  t.after(() => rmSync(rebuild, { recursive: true, force: true }));
  const standaloneArchive = join(rebuild, "camply_web-2.3.4.tar.gz");
  cpSync(archive, standaloneArchive);
  const rebuilt = spawnSync(
    "uv",
    [
      "build",
      "--wheel",
      standaloneArchive,
      "--out-dir",
      join(rebuild, "wheels"),
    ],
    {
      cwd: rebuild,
      encoding: "utf8",
      env: { ...process.env, UV_PYTHON: "3.15" },
    },
  );
  assert.equal(rebuilt.status, 0, rebuilt.stderr);
  assert.deepEqual(readdirSync(join(rebuild, "wheels")), [
    ".gitignore",
    "camply_web-2.3.4-py3-none-any.whl",
  ]);
  for (const wheel of [
    join(directory, "dist/camply_web-2.3.4-py3-none-any.whl"),
    join(rebuild, "wheels/camply_web-2.3.4-py3-none-any.whl"),
  ]) {
    const listed = spawnSync("unzip", ["-Z1", wheel], { encoding: "utf8" });
    assert.equal(listed.status, 0, listed.stderr);
    for (const file of [
      "camply/py.typed",
      "camply/db/migrations/env.py",
      "camply/db/migrations/script.py.mako",
      "camply/server/gunicorn.py",
      "camply/server/static/index.html",
    ])
      assert.ok(listed.stdout.split("\n").includes(file), file);
    assert.match(
      listed.stdout,
      /camply_web-2\.3\.4\.dist-info\/(?:licenses\/)?LICENSE/,
    );
  }
});

test("runtime defaults and compatibility checks preserve the Python support policy", () => {
  assert.equal(
    readFileSync(join(root, ".python-version"), "utf8").trim(),
    "3.15",
  );
  assert.match(
    readFileSync(join(root, "Dockerfile"), "utf8"),
    /ARG PYTHON_VERSION=3\.15/,
  );
  const setupBackend = readFileSync(
    join(root, ".github/actions/setup-backend/action.yaml"),
    "utf8",
  );
  assert.match(
    setupBackend,
    /python-version: \$\{\{ inputs\.python-version \}\}/,
  );
  assert.doesNotMatch(setupBackend, /python-version-file:/);
  const ci = readFileSync(
    join(root, ".github/workflows/ci-checks.yaml"),
    "utf8",
  );
  assert.match(ci, /python: "3\.11"/);
  assert.match(ci, /task: backend:test/);
});

test("push bridge release image includes Firebase without changing the default image", (t) => {
  const result = task(fixture(t), ["release:push-bridge", "--", "--print"], {
    CI: "true",
    RELEASE_VERSION: "2.3.4",
    GITHUB_SHA: "0123456789abcdef",
  });
  assert.equal(result.status, 0, result.stderr);
  const target = JSON.parse(result.stdout).target["backend-push-bridge"];
  assert.equal(target.args.CAMPLY_INSTALL_PUSH_BRIDGE, "1");
  assert.deepEqual(target.tags, [
    "ghcr.io/juftin/camply-web:v2.3.4-push-bridge",
    "ghcr.io/juftin/camply-web:latest-push-bridge",
  ]);
});

for (const [version, major] of [
  ["1.2.3", "v1"],
  ["2.3.4", "v2"],
]) {
  test(`release ${version} publishes ${major}, v${version}, a seven-character SHA, and latest`, (t) => {
    const directory = fixture(t);
    const result = task(directory, ["publish", "--", "--print"], {
      CI: "true",
      RELEASE_VERSION: version,
      GITHUB_SHA: "0123456789abcdef",
    });
    assert.equal(result.status, 0, result.stderr);
    const plan = JSON.parse(result.stdout);
    assert.deepEqual(plan.group.default.targets, ["backend"]);
    const target = plan.target.backend;
    assert.deepEqual(target.tags, [
      `ghcr.io/juftin/camply-web:${major}`,
      `ghcr.io/juftin/camply-web:v${version}`,
      "ghcr.io/juftin/camply-web:0123456",
      `ghcr.io/juftin/camply-web:latest`,
    ]);
    assert.equal(target.labels["org.opencontainers.image.version"], version);
    assert.equal(
      target.labels["org.opencontainers.image.revision"],
      "0123456789abcdef",
    );
    assert.equal(
      target.labels["org.opencontainers.image.source"],
      "https://github.com/juftin/camply-web",
    );
    assert.equal(target.context, ".");
    assert.equal(target.target, "camply");
    assert.equal(target.dockerfile, "Dockerfile");
  });
}

test("main builds publish SHA and latest without changing numbered release tags", (t) => {
  const result = task(fixture(t), ["publish:latest", "--", "--print"], {
    CI: "true",
    GITHUB_SHA: "0123456789abcdef",
    RELEASE_VERSION: "2.3.4",
  });
  assert.equal(result.status, 0, result.stderr);
  const plan = JSON.parse(result.stdout);
  const target = plan.target.backend;
  assert.deepEqual(target.tags, [
    "ghcr.io/juftin/camply-web:0123456",
    "ghcr.io/juftin/camply-web:latest",
  ]);
  assert.equal(
    target.labels["org.opencontainers.image.version"],
    "sha-0123456789abcdef",
  );
  assert.equal(
    target.labels["org.opencontainers.image.revision"],
    "0123456789abcdef",
  );
});

test("main publication requires CI and a source revision", (t) => {
  const directory = fixture(t);
  for (const env of [
    { GITHUB_SHA: "0123456789abcdef" },
    { CI: "true", GITHUB_SHA: "" },
  ]) {
    const result = task(directory, ["publish:latest", "--", "--print"], env);
    assert.notEqual(result.status, 0, JSON.stringify(env));
    assert.match(result.stderr, /CI|GITHUB_SHA/);
  }
});

test("release publication requires a valid Git revision for its SHA tag", (t) => {
  const directory = fixture(t);
  for (const revision of [
    "",
    "123456",
    "not-a-git-sha",
    "0123456; touch unexpected-file",
  ]) {
    const result = task(directory, ["publish", "--", "--print"], {
      CI: "true",
      RELEASE_VERSION: "1.2.3",
      GITHUB_SHA: revision,
    });
    assert.notEqual(result.status, 0, revision);
    assert.match(result.stderr, /GITHUB_SHA/);
  }
});

test("publication requires CI and a stable release version", (t) => {
  const directory = fixture(t);
  for (const env of [
    { RELEASE_VERSION: "2.3.4" },
    { CI: "false", RELEASE_VERSION: "2.3.4" },
    { CI: "true" },
    { CI: "true", RELEASE_VERSION: "latest" },
    { CI: "true", RELEASE_VERSION: "2.3.4-beta.1" },
  ]) {
    const result = task(directory, ["publish", "--", "--print"], {
      GITHUB_SHA: "0123456789abcdef",
      ...env,
    });
    assert.notEqual(result.status, 0, JSON.stringify(env));
    assert.match(result.stderr, /CI|RELEASE_VERSION/);
  }
});

test("publisher selects the full release tag or exact main SHA and rejects other refs", () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );
  const script = workflow
    .match(/script: \|\n((?: {12}.*\n)+)/)[1]
    .replace(/^ {12}/gm, "");
  const resolve = (context) => {
    const outputs = {};
    new Function("context", "core", script)(context, {
      setOutput: (name, value) => (outputs[name] = value),
    });
    return outputs;
  };
  for (const version of ["1.2.3", "2.0.0", "0.1.0"]) {
    assert.deepEqual(
      resolve({
        eventName: "release",
        sha: "unrelated-main-head",
        payload: { release: { tag_name: `v${version}` } },
      }),
      { ref: `refs/tags/v${version}`, version },
    );
  }
  assert.deepEqual(
    resolve({
      eventName: "push",
      ref: "refs/heads/main",
      sha: "0123456789abcdef",
    }),
    { ref: "0123456789abcdef", version: "" },
  );
  for (const tag of [
    "v1",
    "1.2.3",
    "v01.2.3",
    "v1.2.3-beta.1",
    "v1.2.3+build",
    "v1.2.3\n",
    "v1.2.3; touch unexpected-file",
  ]) {
    assert.throws(() =>
      resolve({
        eventName: "release",
        payload: { release: { tag_name: tag } },
      }),
    );
  }
  for (const context of [
    { eventName: "push", ref: "refs/heads/feature" },
    { eventName: "pull_request", ref: "refs/heads/main" },
  ]) {
    assert.throws(() => resolve(context));
  }
});

test("standard Helm chart publication precedes the optional push bridge image", () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );
  const chart = workflow.indexOf("name: helm - publish matching chart tags");
  const bridge = workflow.indexOf(
    "name: docker - publish hosted push bridge image",
  );
  assert.ok(chart >= 0 && bridge > chart);
});

test("publish workflow does not publish camply-web to PyPI", () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );
  assert.doesNotMatch(workflow, /^\s*pypi:/m);
  assert.doesNotMatch(workflow, /pypi\.org/);
  assert.doesNotMatch(workflow, /publish:python/);
  for (const file of ["Taskfile.yaml", "tasks/release.yaml"]) {
    const content = readFileSync(join(root, file), "utf8");
    assert.doesNotMatch(content, /publish:python/);
    assert.doesNotMatch(content, /uv publish/);
  }
});

test("mobile release builds use the event revision and publish both assets only on release", () => {
  const build = readFileSync(
    join(root, ".github/workflows/mobile-build.yaml"),
    "utf8",
  );
  const workflow = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );
  const [release, publish] = workflow.split("\n  mobile-publish:\n");
  assert.match(release, /release:\s*\n\s+types: \[published\]/);
  assert.doesNotMatch(release, /^  pull_request:/m);
  assert.match(release, /uses: \.\/\.github\/workflows\/mobile-build\.yaml/);
  assert.match(build, /^  workflow_call:/m);
  assert.match(build, /ref: \$\{\{ github\.sha \}\}/);
  assert.doesNotMatch(build, /contents: write/);
  assert.match(build, /secrets:\n\s+ANDROID_KEYSTORE_BASE64:/);
  for (const secret of [
    "ANDROID_KEYSTORE_BASE64",
    "ANDROID_KEYSTORE_PASSWORD",
    "ANDROID_KEY_ALIAS",
    "ANDROID_KEY_PASSWORD",
    "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON",
    "ANDROID_GOOGLE_SERVICES_JSON",
    "CAMPLY_PUSH_BRIDGE_URL",
  ]) {
    assert.ok(
      workflow.includes(`secrets.${secret}`),
      `publish.yaml must forward ${secret}`,
    );
  }
  assert.match(
    build,
    /ANDROID_GOOGLE_SERVICES_JSON: \$\{\{ secrets\.ANDROID_GOOGLE_SERVICES_JSON \}\}/,
  );
  assert.match(
    build,
    /VITE_CAMPLY_PUSH_BRIDGE_URL: \$\{\{ secrets\.CAMPLY_PUSH_BRIDGE_URL \}\}/,
  );
  assert.ok(
    build.indexOf("node scripts/mobile-android-config.mjs") <
      build.indexOf("task: mobile:android:release"),
  );
  assert.match(build, /continue-on-error: true/);
  assert.match(build, /steps\.play-upload\.outcome == 'failure'/);
  assert.match(publish, /github\.event_name == 'release'/);
  assert.match(publish, /needs: \[mobile\]/);
  assert.match(build, /name: camply-\$\{\{ matrix\.platform \}\}/);
  assert.match(publish, /pattern: camply-\*/);
  for (const filename of [
    "camply-android-release.apk",
    "camply-android-release.aab",
    "camply-ios-simulator.zip",
  ]) {
    assert.ok(build.includes(filename), filename);
    assert.ok(publish.includes(filename), filename);
  }
});

test("mobile Android release requires matching Firebase configuration and an HTTPS relay origin", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "camply-firebase-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const destination = join(directory, "google-services.json");
  const config = JSON.stringify({
    client: [
      {
        client_info: {
          android_client_info: { package_name: "com.juftin.camply" },
        },
      },
    ],
  });
  const run = (json, origin) =>
    spawnSync(
      "node",
      [join(root, "scripts/mobile-android-config.mjs"), destination],
      {
        encoding: "utf8",
        env: {
          ...process.env,
          ANDROID_GOOGLE_SERVICES_JSON: json,
          VITE_CAMPLY_PUSH_BRIDGE_URL: origin,
        },
      },
    );
  assert.notEqual(run("", "https://push.example.test").status, 0);
  assert.notEqual(run("invalid", "https://push.example.test").status, 0);
  assert.notEqual(
    run(
      config.replace("com.juftin.camply", "com.example.other"),
      "https://push.example.test",
    ).status,
    0,
  );
  for (const origin of [
    "",
    "http://push.example.test",
    "https://push.example.test/path",
    "https://user@push.example.test",
  ]) {
    assert.notEqual(run(config, origin).status, 0, origin);
  }
  const result = run(config, "https://push.example.test");
  assert.equal(result.status, 0, result.stderr);
  assert.equal(readFileSync(destination, "utf8"), config);
});

test("mobile Play upload checks that the release and tag still match the build", async () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/mobile-build.yaml"),
    "utf8",
  );
  const script = workflow.match(
    /- name: android - verify Play release[\s\S]*?script: \|\n([\s\S]*?)(?=\n      - name:)/,
  )?.[1];
  assert.ok(script, "Play release verification script");
  const run = new Function(
    "context",
    "github",
    `return (async () => {${script}})()`,
  );
  const context = {
    repo: { owner: "example", repo: "camply" },
    sha: "abc",
    payload: { release: { id: 42, tag_name: "v2.3.4" } },
  };
  let release = {
    tag_name: "v2.3.4",
    draft: false,
    published_at: "2026-01-01",
  };
  let sha = "abc";
  const github = {
    rest: {
      repos: {
        getRelease: async (params) => {
          assert.deepEqual(params, { ...context.repo, release_id: 42 });
          return { data: release };
        },
        getCommit: async (params) => {
          assert.deepEqual(params, {
            ...context.repo,
            ref: "refs/tags/v2.3.4",
          });
          return { data: { sha } };
        },
      },
    },
  };
  await run(context, github);
  sha = "different";
  await assert.rejects(run(context, github), /built commit/);
  sha = "abc";
  release = { ...release, draft: true };
  await assert.rejects(run(context, github), /no longer published/);
  release = { ...release, draft: false, published_at: null };
  await assert.rejects(run(context, github), /no longer published/);
  release = { ...release, published_at: "2026-01-01", tag_name: "v2.3.5" };
  await assert.rejects(run(context, github), /no longer published/);
  assert.match(
    workflow,
    /if: steps\.play\.outputs\.enabled == 'true' && steps\.play-release-check\.outcome == 'success'/,
  );
});

test("mobile version mapping derives the temporary 0.x version", () => {
  const script = join(root, "scripts/mobile-version.sh");
  const run = (version) => spawnSync(script, [version], { encoding: "utf8" });

  const stable = run("v2.43.2");
  assert.equal(stable.status, 0, stable.stderr);
  assert.match(stable.stdout, /^MOBILE_VERSION=0\.43\.2$/m);
  assert.match(stable.stdout, /^MOBILE_VERSION_CODE=1430299$/m);

  const prerelease = run("v2.44.0-rc.1");
  assert.equal(prerelease.status, 0, prerelease.stderr);
  assert.match(prerelease.stdout, /^MOBILE_VERSION=0\.44\.0-rc\.1$/m);
  assert.match(prerelease.stdout, /^MOBILE_VERSION_CODE=1440001$/m);

  assert.match(run("v2.44.0-rc.2").stdout, /^MOBILE_VERSION_CODE=1440002$/m);
  assert.match(run("v2.44.0").stdout, /^MOBILE_VERSION_CODE=1440099$/m);
  assert.notEqual(run("v3.0.0").status, 0);
  assert.notEqual(run("v2.44.0-beta.1").status, 0);
  assert.notEqual(run("v2.1000.0").status, 0);
  assert.notEqual(run("main").status, 0);
  assert.notEqual(run("").status, 0);
});

test("the final PR CI status comment includes both mobile builds", () => {
  const ci = readFileSync(join(root, ".github/workflows/ci.yaml"), "utf8");
  const build = readFileSync(
    join(root, ".github/workflows/mobile-build.yaml"),
    "utf8",
  );
  const render = readFileSync(
    join(root, ".github/actions/ci-status-comment/render.mjs"),
    "utf8",
  );
  assert.match(
    ci,
    /^  mobile:\n(?:^    .*\n)*?^    if: github\.event_name == 'pull_request' && !contains\(github\.event\.pull_request\.labels\.\*\.name, 'skip-ci'\)\n(?:^    .*\n)*?^    uses: \.\/\.github\/workflows\/mobile-build\.yaml$/m,
  );
  assert.match(
    ci,
    /^  status-final:\n    name: ci - status \(final\)\n    needs: \[[^\n]+\bmobile\b[^\n]*\]$/m,
  );
  assert.match(build, /platform: android\n\s+description: .+/);
  assert.match(build, /platform: ios\n\s+description: .+/);
  assert.ok(render.includes("mobile-build.yaml"));
});

test("mobile release retries keep existing uploads and use the original release ID", async () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );
  const script = workflow.match(
    /release - attach Android and iOS builds[\s\S]*?script: \|\n([\s\S]+)$/,
  )?.[1];
  assert.ok(script, "mobile release upload script");
  const execute = new Function(
    "context",
    "github",
    "core",
    "require",
    `return (async () => {${script}})()`,
  );
  const context = {
    repo: { owner: "example", repo: "camply-web" },
    sha: "a".repeat(40),
    payload: { release: { id: 42, tag_name: "v2.3.4" } },
  };
  const target = { ...context.repo, release_id: 42 };
  const apk = "camply-android-release.apk";
  const aab = "camply-android-release.aab";
  const zip = "camply-ios-simulator.zip";
  const existing = [];
  const uploads = [];
  let liveTag = "v2.3.4";
  let liveSha = context.sha;
  let uploadFailure = zip;
  const github = {
    rest: {
      repos: {
        async getRelease(params) {
          assert.deepEqual(params, target);
          return { data: { tag_name: liveTag, draft: false } };
        },
        async getCommit(params) {
          assert.deepEqual(params, {
            ...context.repo,
            ref: "refs/tags/v2.3.4",
          });
          return { data: { sha: liveSha } };
        },
        listReleaseAssets() {},
        async uploadReleaseAsset({ name, data, headers, ...params }) {
          assert.deepEqual(params, target);
          assert.equal(data.toString(), `mobile-assets/${name}`);
          assert.equal(headers["content-length"], data.length);
          uploads.push(name);
          if (name === uploadFailure)
            throw new Error("temporary upload failure");
          existing.push({ name, state: "uploaded", size: data.length });
        },
      },
    },
    async paginate(endpoint, params) {
      assert.equal(endpoint, this.rest.repos.listReleaseAssets);
      assert.deepEqual(params, target);
      return existing;
    },
  };
  const run = () =>
    execute(context, github, { info() {} }, (name) => {
      assert.equal(name, "node:fs");
      return { readFileSync: (path) => Buffer.from(path) };
    });

  await assert.rejects(run, /temporary upload failure/);
  assert.deepEqual(uploads.splice(0), [apk, aab, zip]);
  uploadFailure = undefined;
  await run();
  assert.deepEqual(uploads.splice(0), [zip]);
  await run();
  assert.deepEqual(uploads, []);

  existing.splice(0, 2, { name: apk, state: "starter", size: 0 });
  await assert.rejects(run, /camply-android-release\.apk.*starter/);
  assert.deepEqual(uploads, []);
  existing.length = 0;
  liveSha = "b".repeat(40);
  await assert.rejects(run, /tag.*built commit/i);
  liveSha = context.sha;
  liveTag = "v2.3.5";
  await assert.rejects(run, /release.*v2\.3\.4/i);
  assert.deepEqual(uploads, []);
});

test("reusable workflow calls grant all required permissions", () => {
  const release = readFileSync(
    join(root, ".github/workflows/release.yaml"),
    "utf8",
  );
  assert.match(
    release,
    /ci:\s*\n\s+name: ci\s*\n\s+permissions:\s*\n\s+actions: read\s*\n\s+checks: read\s*\n\s+contents: read\s*\n\s+id-token: write\s*\n\s+pull-requests: write/,
  );
  assert.match(
    release,
    /publish-main:\s*\n\s+name: publish - main image and chart[\s\S]*?permissions:\s*\n\s+contents: write\s*\n\s+packages: write\s*\n\s+id-token: write/,
  );
  const publish = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );
  assert.match(
    publish,
    /permissions:\s*\n\s+contents: write\s*\n\s+packages: write\s*\n\s+id-token: write/,
  );
  const ci = readFileSync(join(root, ".github/workflows/ci.yaml"), "utf8");
  assert.match(ci, /permissions:\s+actions: read\s+checks: read/);
});

test("drafts target a CI-verified SHA and publication has independent entry points", () => {
  const release = readFileSync(
    join(root, ".github/workflows/release.yaml"),
    "utf8",
  );

  const publish = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );

  assert.match(release, /name: release - update draft\s+needs: \[ci\]/);
  assert.match(
    release,
    /id: version\s+run: node \.github\/scripts\/release-version\.mjs[\s\S]*?run: \|\s+task release:prepare\s+task dist\s+- name: release - draft next version\s+id: draft\s+if: steps\.version\.outputs\.version != ''\s+uses: juftin\/release-drafter@[a-f0-9]{40}[^\n]*\n\s+with:\s+config-name: release-drafter\.json\s+commitish: \$\{\{ github\.sha \}\}\s+version: \$\{\{ steps\.version\.outputs\.version \}\}\s+from: \$\{\{ steps\.version\.outputs\.from \}\}\s+publish: false/,
  );
  assert.match(release, /name: publish - main image and chart\s+needs: \[ci\]/);
  assert.match(publish, /release:\s+types: \[published\]\s+workflow_call:/);
  assert.match(
    release,
    /attach Python distributions to draft[\s\S]*?RELEASE_ID: \$\{\{ steps\.draft\.outputs\.id \}\}/,
  );
  assert.doesNotMatch(publish, /task dist|attach Python distributions/);
  assert.match(publish, /group: publish-artifacts\s+queue: max/);
});

test("an older release keeps versioned and SHA image tags and skips latest", (t) => {
  const directory = fixture(t);
  const env = {
    CI: "true",
    RELEASE_VERSION: "2.3.4",
    GITHUB_SHA: "0123456789abcdef",
    PUBLISH_LATEST: "false",
  };
  const release = task(directory, ["publish", "--", "--print"], env);
  assert.equal(release.status, 0, release.stderr);
  assert.deepEqual(JSON.parse(release.stdout).target.backend.tags, [
    "ghcr.io/juftin/camply-web:v2",
    "ghcr.io/juftin/camply-web:v2.3.4",
    "ghcr.io/juftin/camply-web:0123456",
  ]);
  const main = task(directory, ["publish:latest", "--", "--print"], env);
  assert.equal(main.status, 0, main.stderr);
  assert.deepEqual(JSON.parse(main.stdout).target.backend.tags, [
    "ghcr.io/juftin/camply-web:0123456",
  ]);
  const bridge = task(directory, ["release:push-bridge", "--", "--print"], env);
  assert.equal(bridge.status, 0, bridge.stderr);
  assert.deepEqual(
    JSON.parse(bridge.stdout).target["backend-push-bridge"].tags,
    ["ghcr.io/juftin/camply-web:v2.3.4-push-bridge"],
  );
});

test("the current main revision controls latest for every publisher", async () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/publish.yaml"),
    "utf8",
  );
  const script = workflow.match(
    /git - resolve latest tag eligibility[\s\S]*?script: \|\n((?: {12}.*\n)+)/,
  )[1];
  const run = new Function(
    "github",
    "context",
    "core",
    "process",
    "return (async () => {" + script + "})()",
  );
  const context = { repo: { owner: "example", repo: "camply-web" } };
  const github = {
    rest: {
      git: {
        async getRef(params) {
          assert.deepEqual(params, { ...context.repo, ref: "heads/main" });
          return { data: { object: { sha: "current-main" } } };
        },
      },
    },
  };
  const outputs = {};
  const core = {
    setOutput: (name, value) => (outputs[name] = value),
    info() {},
  };

  await run(github, context, core, { env: { SOURCE_SHA: "older-draft" } });
  assert.equal(outputs.eligible, false);
  await run(github, context, core, { env: { SOURCE_SHA: "current-main" } });
  assert.equal(outputs.eligible, true);
  assert.equal(
    workflow.match(/PUBLISH_LATEST: \$\{\{ steps.latest.outputs.eligible \}\}/g)
      .length,
    4,
  );
});

test("draft uploads replace partial assets and preserve complete assets for the same commit", async () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/release.yaml"),
    "utf8",
  );
  const script = workflow.match(
    /attach Python distributions to draft[\s\S]*?script: \|\n((?: {12}.*\n|\n)+)/,
  )[1];
  const run = new Function(
    "github",
    "context",
    "require",
    "process",
    "return (async () => {" + script + "})()",
  );
  const context = {
    repo: { owner: "example", repo: "camply-web" },
    sha: "a".repeat(40),
  };
  const process = { env: { RELEASE_ID: "42", RELEASE_VERSION: "2.3.4" } };
  const wheel = "camply_web-2.3.4-py3-none-any.whl";
  const sdist = "camply_web-2.3.4.tar.gz";
  const files = new Map([
    [wheel, Buffer.from("wheel")],
    [sdist, Buffer.from("sdist")],
  ]);
  const assets = [
    { id: 17, name: wheel, state: "uploaded", size: 5, label: context.sha },
    { id: 18, name: sdist, state: "starter", size: 0 },
  ];
  const mutations = [];
  let draft = true;
  const github = {
    rest: {
      repos: {
        async getRelease(params) {
          assert.deepEqual(params, { ...context.repo, release_id: 42 });
          return {
            data: { draft, tag_name: "v2.3.4", target_commitish: context.sha },
          };
        },
        listReleaseAssets() {},
        async deleteReleaseAsset(params) {
          assert.deepEqual(params, { ...context.repo, asset_id: 18 });
          assets.pop();
          mutations.push("delete");
        },
        async uploadReleaseAsset({ name, label, data, headers, ...target }) {
          assert.deepEqual(target, { ...context.repo, release_id: 42 });
          assert.equal(name, sdist);
          assert.equal(label, context.sha);
          assert.equal(data, files.get(sdist));
          assert.equal(headers["content-length"], 5);
          assets.push({ name, label, state: "uploaded", size: data.length });
          mutations.push("upload");
        },
      },
    },
    async paginate() {
      return [...assets];
    },
  };
  const execute = () =>
    run(
      github,
      context,
      () => ({
        readFileSync: (path) => files.get(path.slice(5)),
      }),
      process,
    );

  await execute();
  assert.deepEqual(mutations, ["delete", "upload"]);
  await execute();
  assert.deepEqual(mutations, ["delete", "upload"]);
  draft = false;
  await assert.rejects(execute, /Draft no longer matches/);
  assert.deepEqual(mutations, ["delete", "upload"]);
});

test("PR labeling uses the read-only fork signal and trusted API metadata", () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/release-labels.yaml"),
    "utf8",
  );
  const fork = readFileSync(
    join(root, ".github/workflows/release-fork-labels.yaml"),
    "utf8",
  );
  const config = JSON.parse(
    readFileSync(join(root, ".github/release-drafter.json"), "utf8"),
  );

  assert.match(
    workflow,
    /pull_request:\s+branches: \[main\]\s+types: \[opened, reopened, synchronize, edited\]/,
  );
  assert.match(
    workflow,
    /permissions: \{\}[\s\S]*?head.repo.full_name == github.repository[\s\S]*?pull-requests: write/,
  );
  assert.match(
    workflow,
    /uses: juftin\/release-drafter\/autolabeler@[a-f0-9]{40}/,
  );
  assert.match(workflow, /config-name: release-drafter\.json/);
  assert.match(
    fork,
    /workflow_run:\s+workflows: \[release labels\]\s+types: \[completed\]/,
  );
  assert.match(fork, /head_repository.id != github.event.repository.id/);
  assert.doesNotMatch(
    workflow + fork,
    /pull_request_target|actions\/checkout|download-artifact/,
  );
  assert.equal(config["tag-template"], "v$RESOLVED_VERSION");
  assert.equal(config["sync-labels"], true);
  assert.equal(config["include-commits"], true);
  assert.deepEqual(
    config.autolabeler.find(({ fallback }) => fallback),
    {
      label: "release:none",
      fallback: true,
    },
  );
});

test("trusted fork labeling resolves the live PR instead of trusting event artifacts", async () => {
  const workflow = readFileSync(
    join(root, ".github/workflows/release-fork-labels.yaml"),
    "utf8",
  );
  const script = workflow.match(/script: \|\n((?: {12}.*\n|\n)+)/)[1];
  const execute = new Function(
    "github",
    "context",
    "return (async () => {" + script + "})()",
  );
  const config = readFileSync(
    join(root, ".github/release-drafter.json"),
  ).toString("base64");
  const context = {
    repo: { owner: "example", repo: "camply-web" },
    sha: "trusted-main-sha",
    payload: {
      workflow_run: {
        path: ".github/workflows/release-labels.yaml",
        head_repository: { id: 42, owner: { login: "contributor" } },
        head_branch: "patch-branch",
        pull_requests: [],
      },
    },
  };
  const pr = {
    number: 17,
    title: "✨ New provider",
    head: { repo: { id: 42 } },
    labels: [{ name: "release:patch" }, { name: "skip-ci" }],
  };
  const calls = [];
  const github = {
    rest: {
      pulls: { list() {} },
      repos: {
        async getContent(params) {
          assert.deepEqual(params, {
            ...context.repo,
            ref: context.sha,
            path: ".github/release-drafter.json",
          });
          return { data: { content: config } };
        },
      },
      issues: {
        async addLabels(params) {
          calls.push(["add", params]);
        },
        async removeLabel(params) {
          calls.push(["remove", params]);
        },
      },
    },
    async paginate(endpoint, params) {
      assert.equal(endpoint, this.rest.pulls.list);
      assert.deepEqual(params, {
        ...context.repo,
        state: "open",
        base: "main",
        head: "contributor:patch-branch",
      });
      return [pr, { ...pr, number: 99, head: { repo: { id: 43 } } }];
    },
  };
  await execute(github, context);
  const target = { ...context.repo, issue_number: 17 };
  assert.deepEqual(calls.splice(0), [
    ["add", { ...target, labels: ["release:minor"] }],
    ["remove", { ...target, name: "release:patch" }],
  ]);

  pr.title = "📝 Edit docs";
  pr.labels = [{ name: "release:minor" }, { name: "skip-ci" }];
  await execute(github, context);
  assert.deepEqual(calls.splice(0), [
    ["add", { ...target, labels: ["release:none"] }],
    ["remove", { ...target, name: "release:minor" }],
  ]);

  context.payload.workflow_run.path = ".github/workflows/unrelated.yaml";
  await execute(github, context);
  assert.deepEqual(calls, []);
});

test("release versions keep the previous commit-based Gitmoji rules", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "camply-release-version-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));

  const git = (...args) => {
    const result = spawnSync("git", args, { cwd: directory, encoding: "utf8" });
    assert.equal(result.status, 0, result.stderr);
  };
  const commit = (subject) => git("commit", "--allow-empty", "-m", subject);
  const version = () => {
    const output = join(directory, "output");
    writeFileSync(output, "");
    const result = spawnSync(
      process.execPath,
      [join(root, ".github/scripts/release-version.mjs")],
      {
        cwd: directory,
        env: { ...process.env, GITHUB_OUTPUT: output },
        encoding: "utf8",
      },
    );
    assert.equal(result.status, 0, result.stderr);
    return readFileSync(output, "utf8");
  };

  git("init", "--initial-branch=main");
  git("config", "user.name", "Release Test");
  git("config", "user.email", "test@example.invalid");
  git("config", "commit.gpgsign", "false");
  commit("📝 Initial documentation");
  assert.equal(version(), "");

  commit("🔒️ Harden session validation");
  assert.equal(version(), "version=1.0.0\nfrom=\n");
  git("tag", "v2.7.3");
  git("tag", "v2");
  git("tag", "v3.0.0-beta.1");
  commit("🔨 Update CI");
  commit("📱 Update mobile onboarding");
  commit("📝 Describe a 🐛 fix");
  commit("💥 Internal experiment [skip release]");
  commit("✨ Skip this change\n\n[RELEASE SKIP]");
  assert.equal(version(), "");

  commit(":ambulance: Repair login");
  commit("🐛 Handle a missing callback");
  assert.equal(version(), "version=2.7.4\nfrom=refs/tags/v2.7.3\n");
  commit(":sparkles: Add notifications");
  assert.equal(version(), "version=2.8.0\nfrom=refs/tags/v2.7.3\n");
  commit("💥 Change the API contract");
  assert.equal(version(), "version=3.0.0\nfrom=refs/tags/v2.7.3\n");
});

test("one Python and Nginx image serves every application role", () => {
  const dockerfile = readFileSync(join(root, "Dockerfile"), "utf8");
  assert.match(dockerfile, /AS application-build/i);
  assert.equal((dockerfile.match(/RUN uv build/g) ?? []).length, 1);
  assert.match(dockerfile, /FROM python-base AS camply[\s\S]*USER camply/);
  assert.match(dockerfile, /^ARG CAMPLY_INSTALL_PUSH_BRIDGE=0$/m);
  assert.equal((dockerfile.match(/--extra push-bridge/g) ?? []).length, 1);
  assert.match(
    dockerfile,
    /if \[ "\$CAMPLY_INSTALL_PUSH_BRIDGE" = "1" \]; then set -- "\$@" --extra push-bridge/,
  );
  assert.match(dockerfile, /apt-get install[^\n]*nginx/);
  assert.match(dockerfile, /CMD \["camply", "serve", "backend"\]/);
  assert.doesNotMatch(dockerfile, /envsubst|gettext-base|COPY deploy\/nginx/);
  assert.doesNotMatch(dockerfile, /FROM nginx|AS backend|AS frontend/);
  for (const file of [
    "backend/Dockerfile",
    "frontend/Dockerfile",
    "backend/docker-compose.yaml",
    "frontend/docker-compose.yaml",
  ]) {
    assert.equal(globSync(file, { cwd: root }).length, 0, file);
  }
});

test("required Docker checks share one build and reject unsuccessful build results", () => {
  const ci = readFileSync(
    join(root, ".github/workflows/ci-checks.yaml"),
    "utf8",
  );
  assert.match(
    ci,
    /name: backend - docker build\n\s+description: [^\n]+\n\s+task: build/,
  );
  assert.match(ci, /buildx: \$\{\{ matrix\.buildx/);
  assert.match(
    ci,
    /- name: snapshots - upload reports and visual diffs\n\s+if: failure\(\)/,
  );
});

test("matrix coverage comments use distinct sticky comment IDs", () => {
  const ci = readFileSync(
    join(root, ".github/workflows/ci-checks.yaml"),
    "utf8",
  );
  const taskfileAction = readFileSync(
    join(root, ".github/actions/taskfile/action.yaml"),
    "utf8",
  );
  const titles = [...ci.matchAll(/coverage_title:\s*(\S+)/g)].map(
    (match) => match[1],
  );
  assert.deepEqual(titles, ["Backend", "Frontend"]);
  assert.match(
    taskfileAction,
    /unique-id-for-comment:\s*\$\{\{\s*inputs\.coverage-title\s*\|\|\s*github\.job\s*\}\}/,
  );
});

test("Pages previews run after the Pages check and stay on same-repository PRs", () => {
  const ci = readFileSync(join(root, ".github/workflows/ci.yaml"), "utf8");
  const pagesAction = readFileSync(
    join(root, ".github/actions/cloudflare-pages/action.yaml"),
    "utf8",
  );
  assert.match(ci, /pages:\n    name: frontend - cloudflare pages/);
  assert.match(ci, /uses: \.\/\.github\/actions\/cloudflare-pages/);
  const eligibility = ci.match(
    /PUBLISH_PAGES_PREVIEW: >-\n([\s\S]*?)\n    steps:/,
  )?.[1];
  assert.ok(eligibility);
  for (const condition of [
    "github.event_name == 'pull_request'",
    "github.repository == 'juftin/camply-web'",
    "github.event.pull_request.head.repo.full_name == github.repository",
    "github.actor != 'dependabot[bot]'",
    "github.event.pull_request.user.login != 'dependabot[bot]'",
    "vars.CLOUDFLARE_ACCOUNT_ID != ''",
  ]) {
    assert.ok(eligibility.includes(condition), condition);
  }
  assert.match(
    pagesAction,
    /task: \$\{\{ inputs\.skip-ci == 'true' && 'frontend:build:standalone' \|\| 'frontend:pages:check' \}\}/,
  );
  const preview = pagesAction.match(
    /- name: pages - publish preview\n([\s\S]*?)\n\n/,
  )?.[1];
  assert.ok(preview);
  assert.match(preview, /if: inputs\.publish-preview == 'true'/);
  assert.match(
    preview,
    /PREVIEW_BRANCH: pr-\$\{\{ github\.event\.pull_request\.number \}\}/,
  );
  assert.match(
    preview,
    /task frontend:pages:deploy -- --branch "\$PREVIEW_BRANCH"/,
  );
});

test("skip-ci gates PR checks while preserving eligible Pages previews", () => {
  const ci = readFileSync(join(root, ".github/workflows/ci.yaml"), "utf8");
  assert.match(
    ci,
    /types: \[opened, synchronize, reopened, labeled, unlabeled\]/,
  );
  assert.match(
    ci,
    /^concurrency:\n  group: ci-workflow-\$\{\{ github\.event\.pull_request\.number \|\| github\.run_id \}\}\n  cancel-in-progress: \$\{\{ github\.event_name == 'pull_request' \}\}/m,
  );
  const fullCI =
    "github.event_name != 'pull_request' || !contains(github.event.pull_request.labels.*.name, 'skip-ci')";
  assert.ok(
    ci.includes(
      `    name: full ci checks\n    if: ${fullCI}\n    uses: ./.github/workflows/ci-checks.yaml`,
    ),
  );
  assert.doesNotMatch(ci, /name: \$\{\{ matrix\./);
  const pages = ci.match(/^  pages:\n([\s\S]*?)^  status-start:/m)?.[1];
  assert.ok(pages);
  assert.match(pages, /uses: \.\/\.github\/actions\/cloudflare-pages/);
  assert.match(pages, /skip-ci: \$\{\{ env\.SKIP_CI \}\}/);
  const verification = ci.match(/^  verification:\n([\s\S]*)/m)?.[1];
  assert.ok(verification);
  assert.ok(verification.includes(`if: always() && (${fullCI})`));
  assert.match(verification, /needs: \[checks, pages, mobile\]/);
});

test("Pages production deploys the verified static bundle after main CI", () => {
  const ci = readFileSync(join(root, ".github/workflows/ci.yaml"), "utf8");
  const release = readFileSync(
    join(root, ".github/workflows/release.yaml"),
    "utf8",
  );
  const upload = ci.match(
    /- name: pages - upload verified build\n([\s\S]*?)\n\n/,
  )?.[1];
  const deploy = release.match(/^  cloudflare-pages:\n([\s\S]*?)\n\n/m)?.[1];
  assert.ok(upload);
  assert.ok(deploy);
  assert.match(
    upload,
    /github\.event_name == 'push' &&\s+github\.ref == 'refs\/heads\/main'/,
  );
  const bundle = /name: cloudflare-pages\s+path: src\/frontend\/dist/;
  assert.match(upload, bundle);
  assert.match(release, /on:\s+push:\s+branches: \[main\]/);
  assert.match(deploy, /needs: \[ci\]/);
  assert.match(
    deploy,
    /if: github\.repository == 'juftin\/camply-web' && vars\.CLOUDFLARE_ACCOUNT_ID != ''/,
  );
  assert.match(deploy, bundle);
  assert.match(deploy, /task frontend:pages:deploy -- --branch main/);
});

test("Pages posts and updates a dedicated sticky deployment comment", async () => {
  const pagesAction = readFileSync(
    join(root, ".github/actions/cloudflare-pages/action.yaml"),
    "utf8",
  );
  const status = readFileSync(
    join(root, ".github/actions/ci-status-comment/action.yaml"),
    "utf8",
  );
  assert.match(pagesAction, /pages - start preview comment/);
  assert.match(pagesAction, /pages - update preview comment/);
  assert.match(
    pagesAction,
    /!cancelled\(\) && inputs\.publish-preview == 'true'/,
  );
  assert.doesNotMatch(status, /Cloudflare Pages/);

  assert.equal(
    parseWranglerDeploymentUrl(
      '{"type":"other"}\n{"type":"pages-deploy","version":1,"url":"https://abc.camply-81r.pages.dev"}\n',
    ),
    "https://abc.camply-81r.pages.dev",
  );
  assert.throws(() => parseWranglerDeploymentUrl('{"type":"other"}\n'));

  const logsUrl = "https://github.com/example/camply/actions/runs/42/job/7";
  const pending = formatPagesPreviewComment({
    shortSha: "0123456",
    logsUrl,
    outcome: "pending",
  });
  const succeeded = formatPagesPreviewComment({
    shortSha: "0123456",
    logsUrl,
    outcome: "success",
    deploymentUrl: "https://abc.camply-81r.pages.dev",
    branchUrl: "https://pr-12.camply-81r.pages.dev/",
  });
  const failed = formatPagesPreviewComment({
    shortSha: "0123456",
    logsUrl,
    outcome: "failure",
  });
  for (const comment of [pending, succeeded, failed]) {
    assert.doesNotMatch(comment, /href="https:\/\/pages\.dev/);
    assert.match(comment, /<table>/);
    assert.ok(comment.includes("<code>0123456</code>"));
    assert.ok(comment.includes(`[View logs](${logsUrl})`));
  }
  assert.match(pending, /Preview deployment in progress/);
  assert.match(failed, /Preview deployment failed/);
  assert.ok(
    succeeded.includes(
      '<a href="https://abc.camply-81r.pages.dev">https://abc.camply-81r.pages.dev</a>',
    ),
  );
  assert.ok(
    succeeded.includes(
      '<a href="https://pr-12.camply-81r.pages.dev/">https://pr-12.camply-81r.pages.dev/</a>',
    ),
  );

  const updated = [];
  const github = {
    rest: {
      issues: {
        listComments: Symbol("issues.listComments"),
        async updateComment(params) {
          updated.push(params);
        },
        async createComment() {
          throw new Error("should update existing comment");
        },
      },
    },
    async paginate() {
      return [
        {
          id: 99,
          body: "<!-- add-pr-comment:camply-cloudflare-pages -->\nold",
        },
      ];
    },
  };
  const context = {
    repo: { owner: "example", repo: "camply" },
    runId: 42,
    serverUrl: "https://github.com",
    sha: "0123456789abcdef",
    payload: {
      pull_request: { number: 12, head: { sha: "0123456789abcdef" } },
    },
  };
  const result = await upsertPagesPreviewComment({
    github,
    context,
    env: { CHECK_RUN_ID: "7", OUTCOME: "pending" },
  });
  assert.equal(result.action, "updated");
  assert.equal(updated.length, 1);
  assert.equal(updated[0].comment_id, 99);
  assert.match(updated[0].body, /^<!-- camply-cloudflare-pages -->\n/);
});

test("GitHub Pages artifact wait polls Octokit and warns on timeout", async () => {
  const warnings = [];
  const core = { warning: (msg) => warnings.push(msg) };
  const context = { repo: { owner: "example", repo: "camply" }, runId: 42 };
  let calls = 0;
  const found = await waitForPagesArtifact({
    github: {
      rest: {
        actions: {
          async listWorkflowRunArtifacts(params) {
            assert.deepEqual(params, {
              owner: "example",
              repo: "camply",
              run_id: 42,
              name: "github-pages",
            });
            calls += 1;
            return { data: { artifacts: calls === 2 ? [{ id: 77 }] : [] } };
          },
        },
      },
    },
    context,
    core,
    env: { ARTIFACT_ID: "77" },
    attempts: 3,
    sleep: async () => {},
  });
  assert.equal(found, true);
  assert.equal(calls, 2);
  assert.deepEqual(warnings, []);

  const timedOut = await waitForPagesArtifact({
    github: {
      rest: {
        actions: {
          async listWorkflowRunArtifacts() {
            return { data: { artifacts: [] } };
          },
        },
      },
    },
    context,
    core,
    env: { ARTIFACT_ID: "88" },
    attempts: 2,
    sleep: async () => {},
  });
  assert.equal(timedOut, false);
  assert.equal(warnings.length, 1);
  assert.match(warnings[0], /88/);

  const deleted = [];
  const pruned = await waitForPagesArtifact({
    github: {
      rest: {
        actions: {
          async listWorkflowRunArtifacts() {
            return {
              data: { artifacts: [{ id: 10 }, { id: 20 }, { id: 77 }] },
            };
          },
          async deleteArtifact(params) {
            deleted.push(params);
          },
        },
      },
    },
    context,
    core,
    env: { ARTIFACT_ID: "77" },
    attempts: 1,
    sleep: async () => {},
  });
  assert.equal(pruned, true);
  assert.deepEqual(deleted, [
    { owner: "example", repo: "camply", artifact_id: 10 },
    { owner: "example", repo: "camply", artifact_id: 20 },
  ]);
});

async function renderCiStatus(directory, stage, checkRuns) {
  const listForSuite = Symbol("checks.listForSuite");
  const listComments = Symbol("issues.listComments");
  const created = [];
  const github = {
    rest: {
      actions: {
        async getWorkflowRun(params) {
          assert.deepEqual(params, {
            owner: "example",
            repo: "camply",
            run_id: 42,
          });
          return { data: { check_suite_id: 101 } };
        },
      },
      checks: { listForSuite },
      issues: {
        listComments,
        async createComment(params) {
          created.push(params);
          return { data: { id: 500 } };
        },
        async updateComment() {
          throw new Error("unexpected update");
        },
      },
    },
    async paginate(endpoint, params) {
      if (endpoint === listForSuite) {
        assert.deepEqual(params, {
          owner: "example",
          repo: "camply",
          check_suite_id: 101,
          per_page: 100,
        });
        return checkRuns;
      }
      if (endpoint === listComments) {
        assert.deepEqual(params, {
          owner: "example",
          repo: "camply",
          issue_number: 12,
          per_page: 100,
        });
        return [];
      }
      throw new Error("unexpected paginate endpoint");
    },
  };
  const context = {
    repo: { owner: "example", repo: "camply" },
    runId: 42,
    runNumber: 12,
    serverUrl: "https://github.com",
    sha: "fedcba9876543210",
    payload: {
      pull_request: { number: 12, head: { sha: "0123456789abcdef" } },
    },
  };
  await renderCiStatusComment({
    github,
    context,
    env: { STAGE: stage },
    cwd: directory,
  });
  assert.equal(created.length, 1);
  assert.match(created[0].body, /^<!-- camply-ci-status -->\n/);
  return created[0].body;
}

test("CI status renders the current workflow's check suite", async (t) => {
  const action = readFileSync(
    join(root, ".github/actions/ci-status-comment/action.yaml"),
    "utf8",
  );
  assert.match(action, /uses: actions\/github-script@/);
  assert.ok(action.includes('join(process.env.ACTION_PATH, "render.mjs")'));
  const directory = mkdtempSync(join(tmpdir(), "camply-ci-comment-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const log = "https://github.com/example/camply/actions/runs/42/job/7";
  const check = {
    name: "full ci checks / frontend - test",
    details_url: log,
    status: "completed",
    conclusion: "success",
    started_at: "2026-01-01T00:00:00Z",
    completed_at: "2026-01-01T00:01:02Z",
  };
  const comment = await renderCiStatus(directory, "complete", [
    check,
    { ...check, name: "ci - status (start) / update" },
    { ...check, name: "full ci checks / ci - status (checks) / update" },
    { ...check, name: "backend - test", conclusion: "failure" },
  ]);
  assert.match(comment, /1 failed, 1 passed/);
  assert.ok(comment.includes("| Job | Description | Status | Duration |"));
  assert.ok(
    comment.includes(`[frontend - test](${log}) | — | ✅ success | 1m 2s`),
  );
  assert.ok(
    comment.includes(`[backend - test](${log}) | — | ❌ failure | 1m 2s`),
  );
  assert.doesNotMatch(comment, /ci - status/);
});

test("skip-ci renders skipped jobs alongside the live Cloudflare Pages check", async (t) => {
  const ci = readFileSync(join(root, ".github/workflows/ci.yaml"), "utf8");
  const ciStatus = readFileSync(
    join(root, ".github/workflows/ci-status.yaml"),
    "utf8",
  );
  const status = ci.match(/^  status-start:\n([\s\S]*?)^  status-final:/m)?.[1];
  assert.ok(status);
  assert.match(
    status,
    /if: github\.event_name == 'pull_request' && !github\.event\.pull_request\.head\.repo\.fork\n/,
  );
  assert.match(status, /uses: \.\/\.github\/workflows\/ci-status\.yaml/);
  assert.match(
    status,
    /stage: \$\{\{ contains\(github\.event\.pull_request\.labels\.\*\.name, 'skip-ci'\) && 'skipped' \|\| 'running' \}\}/,
  );
  const final = ci.match(/^  status-final:\n([\s\S]*?)^  verification:/m)?.[1];
  assert.ok(final);
  assert.match(final, /needs: \[checks, pages, mobile, status-start\]/);
  assert.match(final, /uses: \.\/\.github\/workflows\/ci-status\.yaml/);
  assert.match(
    final,
    /stage: \$\{\{ contains\(github\.event\.pull_request\.labels\.\*\.name, 'skip-ci'\) && 'skipped' \|\| 'complete' \}\}/,
  );
  assert.match(
    ciStatus,
    /sparse-checkout: \|\n\s+\.github\/actions\/ci-status-comment\n\s+\.github\/actions\/lib\n\s+\.github\/workflows\n/,
  );

  if (spawnSync("yq", ["--version"]).error?.code === "ENOENT") {
    t.skip("yq is required to render skipped jobs locally");
    return;
  }
  const directory = mkdtempSync(join(tmpdir(), "camply-skipped-ci-comment-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const workflows = join(directory, ".github/workflows");
  mkdirSync(workflows, { recursive: true });
  writeFileSync(
    join(workflows, "ci-checks.yaml"),
    `jobs:
  backend:
    strategy:
      matrix:
        include:
          - name: backend - test - 3.15
            description: Run backend pytest suite on Python 3.15
          - name: backend - lint
            description: Lint Python code
  smoke:
    name: smoke check
    env:
      CI_DESCRIPTION: Run smoke verification
  status-checks:
    name: ci - status (checks)
`,
  );
  writeFileSync(
    join(workflows, "ci.yaml"),
    `jobs:
  pages:
    name: frontend - cloudflare pages
    env:
      CI_DESCRIPTION: Verify Pages bundle and deploy PR preview
`,
  );
  const run = "https://github.com/example/camply/actions/runs/42";
  const pagesLog = `${run}/job/7`;
  const comment = await renderCiStatus(directory, "skipped", [
    {
      name: "frontend - cloudflare pages",
      details_url: pagesLog,
      status: "completed",
      conclusion: "success",
      started_at: "2026-01-01T00:00:00Z",
      completed_at: "2026-01-01T00:01:02Z",
    },
    { name: "full ci checks", status: "completed", conclusion: "skipped" },
  ]);
  assert.match(comment, /### ⏭️ CI Status — 1 passed, 3 skipped/);
  assert.match(comment, /Full CI checks skipped.*`skip-ci` label/);
  assert.match(comment, /<summary>Show 4 jobs<\/summary>/);
  assert.ok(comment.includes("| Job | Description | Status | Duration |"));
  assert.deepEqual(comment.match(/^\| .+ \| ⏭️ skipped \| — \|$/gm), [
    "| backend - lint | Lint Python code | ⏭️ skipped | — |",
    "| backend - test - 3.15 | Run backend pytest suite on Python 3.15 | ⏭️ skipped | — |",
    "| smoke check | Run smoke verification | ⏭️ skipped | — |",
  ]);
  assert.ok(
    comment.includes(
      `| [frontend - cloudflare pages](${pagesLog}) | Verify Pages bundle and deploy PR preview | ✅ success | 1m 2s |`,
    ),
  );
  assert.ok(comment.includes(`[Workflow run #12](${run})`));

  const failedComment = await renderCiStatus(directory, "skipped", [
    {
      name: "frontend - cloudflare pages",
      details_url: pagesLog,
      status: "completed",
      conclusion: "failure",
      started_at: "2026-01-01T00:00:00Z",
      completed_at: "2026-01-01T00:01:02Z",
    },
  ]);
  assert.match(failedComment, /### ❌ CI Status — 1 failed, 3 skipped/);

  const runningComment = await renderCiStatus(directory, "skipped", [
    {
      name: "frontend - cloudflare pages",
      details_url: pagesLog,
      status: "in_progress",
      conclusion: null,
      started_at: "2026-01-01T00:00:00Z",
      completed_at: null,
    },
  ]);
  assert.match(
    runningComment,
    /### ⏳ CI Status — 1 running\/queued, 3 skipped/,
  );
});

test("distributed Compose retains services, persistent storage, and API relationships", () => {
  const rendered = spawnSync(
    "docker",
    ["compose", "--env-file", "/dev/null", "config", "--format", "json"],
    {
      cwd: root,
      encoding: "utf8",
      env: {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
        COMPOSE_DISABLE_ENV_FILE: "1",
      },
    },
  );
  assert.equal(rendered.status, 0, rendered.stderr);
  const config = JSON.parse(rendered.stdout);
  assert.deepEqual(Object.keys(config.services).sort(), [
    "backend",
    "celery-beat",
    "celery-worker",
    "db",
    "frontend",
    "prometheus",
    "valkey",
  ]);
  assert.deepEqual(Object.keys(config.volumes).sort(), [
    "db_data",
    "prometheus_data",
    "valkey_data",
  ]);
  for (const name of ["backend", "celery-worker", "celery-beat"]) {
    const service = config.services[name];
    assert.equal(service.image, "ghcr.io/juftin/camply-web:local");
    assert.equal(service.build.context, root.replace(/\/$/, ""));
    assert.equal(service.build.target, "camply");
    assert.equal(service.environment.CAMPLY_DB_HOST, "db");
    assert.equal(
      service.environment.CAMPLY_VALKEY_URL,
      "redis://valkey:6379/0",
    );
    assert.equal(service.depends_on.db.condition, "service_healthy");
    assert.ok(
      service.volumes.some(
        (volume) =>
          volume.type === "bind" &&
          volume.source.endsWith("/.data/camply") &&
          volume.target === "/home/camply/.local/share/camply",
      ),
    );
  }
  for (const name of ["frontend", "celery-worker", "celery-beat"]) {
    assert.equal(config.services[name].image, config.services.backend.image);
    assert.deepEqual(
      config.services[name].build,
      config.services.backend.build,
    );
  }
  for (const name of ["backend", "frontend", "celery-worker", "celery-beat"]) {
    assert.equal(config.services[name].stop_grace_period, "1m0s");
  }
  assert.equal(config.services.frontend.stop_signal, "SIGQUIT");
  assert.equal(
    config.services.frontend.environment.CAMPLY_BACKEND_URL,
    "http://backend:8000",
  );
  for (const name of ["backend", "celery-worker", "celery-beat"]) {
    assert.equal(config.services[name].stop_signal, "SIGTERM");
  }
  assert.deepEqual(config.services.frontend.command, [
    "camply",
    "serve",
    "frontend",
  ]);
  assert.deepEqual(config.services["celery-worker"].command, [
    "camply",
    "serve",
    "worker",
  ]);
  assert.deepEqual(config.services["celery-beat"].command, [
    "camply",
    "serve",
    "beat",
    "--sync-providers",
  ]);
  for (const name of ["celery-worker", "celery-beat"]) {
    assert.equal(
      config.services[name].depends_on.backend.condition,
      "service_healthy",
    );
  }
  assert.equal(
    config.services.frontend.depends_on.backend.condition,
    "service_healthy",
  );
  for (const [name, role] of Object.entries({
    backend: "backend",
    frontend: "frontend",
    "celery-worker": "worker",
    "celery-beat": "beat",
  })) {
    assert.deepEqual(config.services[name].healthcheck.test, [
      "CMD",
      "camply",
      "serve",
      "healthcheck",
      role,
    ]);
  }
  assert.ok(
    config.services.prometheus.volumes.some(
      (volume) =>
        volume.source.endsWith(
          "/deploy/monitoring/prometheus/prometheus.yml",
        ) && volume.read_only,
    ),
  );
});

test("Compose passes a custom backend URL to the frontend", () => {
  const backend = "http://synthetic-api.internal:9000";
  const rendered = spawnSync(
    "docker",
    ["compose", "--env-file", "/dev/null", "config", "--format", "json"],
    {
      cwd: root,
      encoding: "utf8",
      env: {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
        COMPOSE_DISABLE_ENV_FILE: "1",
        CAMPLY_BACKEND_URL: backend,
      },
    },
  );
  assert.equal(rendered.status, 0, rendered.stderr);
  assert.equal(
    JSON.parse(rendered.stdout).services.frontend.environment
      .CAMPLY_BACKEND_URL,
    backend,
  );
});

test("deploy/compose GHCR flavors render cleanly with docker compose config", () => {
  const baseEnv = {
    PATH: process.env.PATH,
    HOME: process.env.HOME,
    COMPOSE_DISABLE_ENV_FILE: "1",
  };

  for (const [file, extraEnv, expectedServices] of [
    [
      "deploy/compose/docker-compose.yaml",
      {},
      [
        "backend",
        "celery-beat",
        "celery-worker",
        "db",
        "frontend",
        "prometheus",
        "valkey",
      ],
    ],
    ["deploy/compose/docker-compose.standalone.yaml", {}, ["camply"]],
    [
      "deploy/compose/docker-compose.production.yaml",
      {
        POSTGRES_PASSWORD: "synthetic-strong-password",
        CAMPLY_APP_URL: "https://camply.example.com",
      },
      [
        "backend",
        "celery-beat",
        "celery-worker",
        "db",
        "frontend",
        "prometheus",
        "valkey",
      ],
    ],
  ]) {
    const rendered = spawnSync(
      "docker",
      [
        "compose",
        "-f",
        file,
        "--env-file",
        "/dev/null",
        "config",
        "--format",
        "json",
      ],
      {
        cwd: root,
        encoding: "utf8",
        env: { ...baseEnv, ...extraEnv },
      },
    );
    assert.equal(rendered.status, 0, `${file}: ${rendered.stderr}`);
    const config = JSON.parse(rendered.stdout);
    assert.deepEqual(Object.keys(config.services).sort(), expectedServices);
    for (const [name, service] of Object.entries(config.services)) {
      assert.equal(service.build, undefined, `${file}:${name} must not build`);
    }
  }

  const missingSecrets = spawnSync(
    "docker",
    [
      "compose",
      "-f",
      "deploy/compose/docker-compose.production.yaml",
      "--env-file",
      "/dev/null",
      "config",
      "--format",
      "json",
    ],
    {
      cwd: root,
      encoding: "utf8",
      env: baseEnv,
    },
  );
  assert.notEqual(missingSecrets.status, 0);
  // Compose reports whichever missing required variable it visits first.
  assert.match(
    missingSecrets.stderr,
    /required variable (?:POSTGRES_PASSWORD|CAMPLY_APP_URL) is missing a value/,
  );
});
