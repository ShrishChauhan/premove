import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier/flat";
import jsdoc from "eslint-plugin-jsdoc";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // TSDoc on exported items. Rules in docs/reference/documentation-style.md.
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
      // Destructured React props are typed. They need no @param.
      "jsdoc/require-param": ["error", { checkDestructuredRoots: false }],
      "jsdoc/check-param-names": "error",
      // TypeScript holds the types.
      "jsdoc/no-types": "error",
    },
  },
  // Last, so it turns off style rules that fight prettier.
  prettier,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // Stockfish build, copied from node_modules.
    "public/engine/**",
  ]),
]);

export default eslintConfig;
