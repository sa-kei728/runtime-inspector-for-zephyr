import Head from "@docusaurus/Head";
import { useDocsSidebar } from "@docusaurus/plugin-content-docs/client";
import Layout from "@theme-original/DocItem/Layout";

const JAPANESE = ["japanese", "specification"];

/** Browsers choose the shapes of the characters, and screen readers the voice, by the language of the page. */
export default function DocItemLayout(props) {
  const lang = JAPANESE.includes(useDocsSidebar()?.name) ? "ja" : "en";
  return (
    <>
      <Head>
        <html lang={lang} />
      </Head>
      <Layout {...props} />
    </>
  );
}
