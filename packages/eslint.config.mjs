// Shared ESLint config for every package in packages/. ESLint finds it from each package folder.
import { defineConfig, globalIgnores } from "eslint/config";
import prettier from "eslint-config-prettier/flat";
import jsdoc from "eslint-plugin-jsdoc";
import tseslint from "typescript-eslint";

export default defineConfig([
  ...tseslint.configs.recommended,
  // TSDoc on exported items. Same rules as web/eslint.config.mjs and
  // docs/reference/documentation-style.md.
  {
    plugins: { jsdoc },
    rules: {
      "jsdoc/require-jsdoc": [
        "error",
        {
          publicOnly: true,
          require: { FunctionDeclaration: true, ArrowFunctionExpression: true },
          contexts: ["TSTypeAliasDeclaration", "TSInterfaceDeclaration"],
        },
      ],
      "jsdoc/require-param": "error",
      "jsdoc/check-param-names": "error",
      // TypeScript holds the types.
      "jsdoc/no-types": "error",
    },
  },
  // Last, so it turns off style rules that fight prettier.
  prettier,
  globalIgnores([
    "**/node_modules/**",
    // Generated from openapi.json.
    "**/schema.d.ts",
  ]),
]);
