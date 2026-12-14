import { execFileSync } from "node:child_process";
import { appendFileSync } from "node:fs";
import config from "../release-drafter.json" with { type: "json" };

const git = (...args) => execFileSync("git", args, { encoding: "utf8" }).trim();
const stableTag = /^v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)$/;
const previous = git("tag", "--merged", "HEAD", "--sort=-version:refname")
  .split("\n")
  .find((tag) => stableTag.test(tag));
const subjects = git(
  "log",
  "-z",
  "--format=%B",
  previous ? `${previous}..HEAD` : "HEAD",
)
  .split("\0")
  .filter((message) => !/\[skip\s+release\]|\[release\s+skip\]/i.test(message))
  .map((message) => message.split("\n", 1)[0].trim());
const bumpOrder = ["major", "minor", "patch"];
const bump = bumpOrder.findIndex((type) =>
  config.autolabeler
    .find(({ label }) => label === `release:${type}`)
    .title.some((pattern) => {
      const matcher = new RegExp(pattern.slice(1, -1));
      return subjects.some((subject) => matcher.test(subject));
    }),
);

if (bump !== -1) {
  const version = previous
    ? previous.slice(1).split(".").map(BigInt)
    : [1n, 0n, 0n];
  if (previous) {
    version[bump] += 1n;
    version.fill(0n, bump + 1);
  }

  appendFileSync(
    process.env.GITHUB_OUTPUT,
    `version=${version.join(".")}\nfrom=${previous ? `refs/tags/${previous}` : ""}\n`,
  );
}
