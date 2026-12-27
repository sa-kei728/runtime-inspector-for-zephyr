// The archive under test: that of ZRI_ZIP, or one that is packed from the built dashboard before the tests.

import { execFileSync } from "node:child_process";
import { PYTHON, PYTHON_OPTIONS } from "./python.ts";

const OWN = "../build/zri-v0.0.0.zip";

export const archive = () => process.env.ZRI_ZIP ?? OWN;

export default function pack() {
  if (process.env.ZRI_ZIP) return;
  execFileSync(PYTHON, [...PYTHON_OPTIONS, "../scripts/make_release.py", "v0.0.0", "../build"], { stdio: "inherit" });
}
