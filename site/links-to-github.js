import fs from "node:fs";
import path from "node:path";

/** Remark plugin: links to files that are not pages of the site lead to GitHub. A missing file stops the build. */
export default function linksToGitHub({ root, repository, documents }) {
  const isPage = (file) => documents.some((pattern) => path.matchesGlob(file, pattern));

  const change = (node, folder) => {
    if (["link", "definition"].includes(node.type) && !/^([a-z][a-z+.-]*:|#|\/)/i.test(node.url)) {
      const [target, ...anchor] = node.url.split("#");
      const absolute = path.resolve(folder, decodeURIComponent(target));
      const file = path.relative(root, absolute).replaceAll(path.sep, "/");
      if (!fs.existsSync(absolute)) throw new Error(`The link ${node.url} leads to ${file}, which does not exist.`);
      if (!isPage(file)) {
        const kind = fs.statSync(absolute).isDirectory() ? "tree" : "blob";
        node.url = [`${repository}/${kind}/main/${encodeURI(file)}`, ...anchor].join("#");
      }
    }
    node.children?.forEach((child) => change(child, folder));
  };
  return (tree, file) => change(tree, path.dirname(file.path));
}
