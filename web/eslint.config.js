import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import hooks from "eslint-plugin-react-hooks";
import ts from "typescript-eslint";

// docs/rules.md says how to use this. eslint-suppressions.json has what was there before.
export default defineConfig(
  globalIgnores(["test-results", "playwright-report"]),
  js.configs.recommended,
  { rules: { complexity: ["error", 10] } },
  {
    files: ["**/*.ts", "**/*.tsx"],
    extends: [ts.configs.recommendedTypeChecked],
    languageOptions: { parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname } },
    rules: {
      "@typescript-eslint/no-unused-vars": "off", // tsc looks for them
      "@typescript-eslint/require-await": "off", // A function can be async because its caller waits for it.
      "@typescript-eslint/no-misused-promises": ["error", { checksVoidReturn: { attributes: false } }], // onClick
    },
  },
  // Not e2e and release: their fixtures have a use() that is not the one of React.
  { files: ["src/**"], extends: [hooks.configs.flat.recommended] },
  {
    files: ["screenshots.mjs"],
    languageOptions: {
      globals: Object.fromEntries(
        // Of Node, and of the page that it runs functions in.
        ["URL", "console", "process", "setTimeout", "CSS", "NodeFilter", "document", "localStorage", "window"].map((name) => [name, "readonly"]),
      ),
    },
  },
);
