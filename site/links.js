import fs from "node:fs";
import path from "node:path";
import { addressOf, isIn } from "./languages.js";

const FALSE = {
  type: "Program",
  sourceType: "module",
  body: [{ type: "ExpressionStatement", expression: { type: "Literal", value: false, raw: "false" } }],
};
const attribute = (name, value) => ({
  type: "mdxJsxAttribute",
  name,
  value: value === false ? { type: "mdxJsxAttributeValueExpression", value: "false", data: { estree: FALSE } } : value,
});

/**
 * Remark plugin: links to files that are not pages of this language lead to the other language or to GitHub.
 * A missing file stops the build.
 */
export default function links({ root, repository, language, siteUrl }) {
  const change = (node, folder) => {
    if (["link", "definition"].includes(node.type) && !/^([a-z][a-z+.-]*:|#|\/)/i.test(node.url)) {
      const [target, ...anchor] = node.url.split("#");
      const absolute = path.resolve(folder, decodeURIComponent(target));
      const file = path.relative(root, absolute).replaceAll(path.sep, "/");
      if (!fs.existsSync(absolute)) throw new Error(`The link ${node.url} leads to ${file}, which does not exist.`);
      const other = language === "en" ? "ja" : "en";
      if (isIn(language, file, path.matchesGlob)) {
        // Docusaurus finds the page, and checks the heading.
      } else if (isIn(other, file, path.matchesGlob)) {
        const page = [siteUrl + (other === "en" ? "" : `${other}/`) + addressOf(file).slice(1), ...anchor].join("#");
        // As the menu of languages does it. Docusaurus would look for the page in this language otherwise.
        const attributes = { href: `pathname://${page}`, autoAddBaseUrl: false, target: "_self", hrefLang: other };
        node.type = "mdxJsxTextElement";
        node.name = "a";
        node.attributes = Object.entries(attributes).map(([name, value]) => attribute(name, value));
      } else {
        const kind = fs.statSync(absolute).isDirectory() ? "tree" : "blob";
        node.url = [`${repository}/${kind}/main/${encodeURI(file)}`, ...anchor].join("#");
      }
    }
    node.children?.forEach((child) => change(child, folder));
  };
  return (tree, file) => change(tree, path.dirname(file.path));
}
