import { execFileSync } from "node:child_process";

// What a user gets with a release. A change of the documents alone does not make them wrong for that release.
const RELEASED = ["host", "target", "web/src"];

/** Return the newest release that the documents of a repository are about, and whether the software has changed since. */
export default function version(root) {
  const git = (...options) => execFileSync("git", options, { cwd: root, encoding: "utf8", stdio: "pipe" }).trim();
  let release;
  try {
    release = git("describe", "--tags", "--abbrev=0", "--match=v*");
  } catch (error) {
    throw new Error(`Found no release in the history of ${root}. Run git fetch --tags --unshallow.`, { cause: error });
  }
  return { release, hasChanged: git("diff", "--name-only", release, "HEAD", "--", ...RELEASED) !== "" };
}
