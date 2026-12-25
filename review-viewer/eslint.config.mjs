import { defineConfig, globalIgnores } from "eslint/config";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default defineConfig([
  // The last two are left behind by versions that were built with Next.js.
  globalIgnores(["dist/**", "static-dist/**", ".next/**", ".vinext/**"]),
  tseslint.configs.recommended,
  reactHooks.configs.flat.recommended,
  {
    files: ["**/*.tsx"],
    rules: {
      // eslint-plugin-react and eslint-plugin-jsx-a11y do not support ESLint 10.
      // These two selectors keep the checks that TypeScript cannot make.
      "no-restricted-syntax": [
        "error",
        {
          selector: [
            "CallExpression[callee.property.name=/^(map|flatMap)$/] > :function > JSXElement.body > JSXOpeningElement:not(:has(JSXAttribute[name.name='key']))",
            "CallExpression[callee.property.name=/^(map|flatMap)$/] > :function > BlockStatement > ReturnStatement > JSXElement > JSXOpeningElement:not(:has(JSXAttribute[name.name='key']))",
          ].join(", "),
          message: "Give each element of a list a key.",
        },
        {
          selector: "JSXOpeningElement[name.name='img']:not(:has(JSXAttribute[name.name='alt']))",
          message: "Give each image an alt text; use alt=\"\" for decoration.",
        },
      ],
    },
  },
]);
