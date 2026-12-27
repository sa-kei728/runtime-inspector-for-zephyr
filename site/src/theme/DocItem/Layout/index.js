import { useDoc } from "@docusaurus/plugin-content-docs/client";
import Layout from "@theme-original/DocItem/Layout";
import { languageOf } from "../../../../languages.js";

/** Browsers choose the shapes of the characters, and screen readers the voice, by the language of the text. */
export default function DocItemLayout(props) {
  const { source } = useDoc().metadata;
  return (
    <div lang={languageOf(source.replace(/^@site\/\.\.\//, ""))}>
      <Layout {...props} />
    </div>
  );
}
