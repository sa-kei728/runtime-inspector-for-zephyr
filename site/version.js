import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

// What a user gets with a release. A change of the documents alone does not make them wrong for that release.
const RELEASED = ["host", "target", "web/src"];

/** Return the newest release that the documents of a repository are about, and whether the software has changed since. */
export default function version(root) {
  const git = (...options) => execFileSync("git", options, { cwd: root, encoding: "utf8", stdio: "pipe" }).trim();
  // When the tests fail after a tag, that version is never published, and its notes go to the next one.
  const release = git("tag", "--merged", "HEAD", "--list", "v*", "--sort=-version:refname")
    .split("\n")
    .find((tag) => tag && fs.existsSync(path.join(root, "docs/releases", `${tag}.md`)));
  if (!release) {
    throw new Error(`Found no tag with notes in docs/releases in the history of ${root}. Run git fetch --tags --unshallow.`);
  }
  return { release, hasChanged: git("diff", "--name-only", release, "HEAD", "--", ...RELEASED) !== "" };
}
