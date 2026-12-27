// The archive under test: one of the built dashboard, or an existing one that ZRI_ZIP names.

import { execFileSync } from "node:child_process";
import { PYTHON, PYTHON_OPTIONS } from "./python.ts";

const VERSION = process.env.ZRI_VERSION ?? "v0.0.0";

export const archive = () => process.env.ZRI_ZIP ?? `../build/zri-${VERSION}.zip`;

export default function pack() {
  if (process.env.ZRI_ZIP) return;
  execFileSync(PYTHON, [...PYTHON_OPTIONS, "../scripts/make_release.py", VERSION, "../build"], { stdio: "inherit" });
}
