import fs from "node:fs";
import path from "node:path";

const PACKAGE = /^(.*[\\/]node_modules[\\/](?:@[^\\/]+[\\/])?[^\\/]+)[\\/]/;
const LICENSE = /^(licen[cs]e|copying)|notice/i;
const ADDED = path.join(__dirname, "licenses"); // for packages that do not contain their license

/** Return the name, the version, and the license texts of a package. */
function describe(folder) {
  const { name, version, license } = JSON.parse(fs.readFileSync(path.join(folder, "package.json"), "utf8"));
  const own = fs.readdirSync(folder).filter((file) => LICENSE.test(file));
  const files = own.map((file) => path.join(folder, file));
  const added = path.join(ADDED, `${name.replace("/", "__")}.txt`);
  if (files.length === 0 && fs.existsSync(added)) files.push(added);
  if (files.length === 0) throw new Error(`${name} (${license}) has no license text. Add it as ${added}.`);
  return [`${name} ${version} (${license})`, ...files.map((file) => fs.readFileSync(file, "utf8").trim())];
}

/** Docusaurus plugin: writes licenses.txt with every package whose code is in the pages. */
export default function licenses({ siteDir }) {
  const collect = (compilation) => {
    // The runtime of the bundler is in the pages too, but it is not a module.
    const folders = new Set([path.join(siteDir, "node_modules/@rspack/core")]);
    const add = (module) => {
      module.modules?.forEach(add); // of modules that were joined
      const found = PACKAGE.exec(module.nameForCondition?.() ?? "");
      if (found) folders.add(found[1]);
    };
    for (const module of compilation.modules) add(module);
    const packages = [...folders].map(describe).sort(([a], [b]) => a.localeCompare(b));
    return packages.map(([title, ...texts]) => `${"=".repeat(80)}\n${title}\n\n${texts.join("\n\n")}\n`).join("\n");
  };

  const plugin = {
    apply(compiler) {
      const { Compilation, sources } = compiler.webpack;
      compiler.hooks.thisCompilation.tap("licenses", (compilation) => {
        const stage = Compilation.PROCESS_ASSETS_STAGE_REPORT;
        compilation.hooks.processAssets.tap({ name: "licenses", stage }, () => {
          compilation.emitAsset("licenses.txt", new sources.RawSource(collect(compilation)));
        });
      });
    },
  };
  return { name: "licenses", configureWebpack: (_, isServer) => (isServer ? {} : { plugins: [plugin] }) };
}
