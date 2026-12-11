import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["dist", "dist-harness", "test-results"] },
  js.configs.recommended,
  tseslint.configs.recommended,
  {
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: "dangerouslySetInnerHTML is banned (D10 section 4).",
        },
        {
          selector: "Property[key.name='dangerouslySetInnerHTML']",
          message: "dangerouslySetInnerHTML is banned (D10 section 4).",
        },
        {
          selector: "Property[key.value='dangerouslySetInnerHTML']",
          message: "dangerouslySetInnerHTML is banned (D10 section 4).",
        },
      ],
      "no-restricted-globals": [
        "error",
        { name: "fetch", message: "Call the API through src/lib/api.ts." },
      ],
      "no-restricted-properties": [
        "error",
        ...["window", "globalThis", "self"].map((object) => ({
          object,
          property: "fetch",
          message: "Call the API through src/lib/api.ts.",
        })),
      ],
    },
  },
  {
    files: ["src/lib/api.ts", "**/*.test.{ts,tsx}", "e2e/**"],
    rules: {
      "no-restricted-globals": "off",
      "no-restricted-properties": "off",
    },
  },
);
