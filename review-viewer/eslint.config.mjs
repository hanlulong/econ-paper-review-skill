import { defineConfig, globalIgnores } from "eslint/config";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

const withoutKey = "JSXElement > JSXOpeningElement:not(:has(> JSXAttribute[name.name='key']))";
const choice = ":matches(ConditionalExpression, LogicalExpression)";
const listCallback = "CallExpression[callee.property.name=/^(map|flatMap|from)$/] > :function";
const block = `${listCallback} > BlockStatement`;
// Child selectors, so that a function inside the callback does not count.
const returned = `:matches(${block} > ReturnStatement, ${block} > IfStatement > ReturnStatement, ${block} > IfStatement > BlockStatement > ReturnStatement)`;
const ariaNames = "activedescendant atomic autocomplete braillelabel brailleroledescription busy checked colcount colindex colindextext colspan controls current describedby description details disabled dropeffect errormessage expanded flowto grabbed haspopup hidden invalid keyshortcuts label labelledby level live modal multiline multiselectable orientation owns placeholder posinset pressed readonly relevant required roledescription rowcount rowindex rowindextext rowspan selected setsize sort valuemax valuemin valuenow valuetext".replaceAll(" ", "|");

export default defineConfig([
  // The last two are left behind by versions that were built with Next.js.
  globalIgnores(["dist/**", "static-dist/**", ".next/**", ".vinext/**"]),
  tseslint.configs.recommended,
  reactHooks.configs.flat.recommended,
  {
    files: ["**/*.tsx"],
    rules: {
      // eslint-plugin-react and eslint-plugin-jsx-a11y do not support ESLint 10,
      // so their rules do not run. These selectors replace the most useful ones.
      // Nothing checks, for example, that a role has the attributes it requires.
      "no-restricted-syntax": [
        "error",
        {
          selector: [
            `${listCallback} > ${withoutKey}`,
            `${listCallback} > ${choice} > ${withoutKey}`,
            `${returned} > ${withoutKey}`,
            `${returned} > ${choice} > ${withoutKey}`,
            `ArrayExpression > ${withoutKey}`,
          ].join(", "),
          message: "Give each element of a list a key.",
        },
        {
          selector: `JSXAttribute[name.name=/^aria-(?!(${ariaNames})$)/]`,
          message: "This is not an ARIA attribute.",
        },
        {
          selector: "JSXOpeningElement[name.name='img']:not(:has(JSXAttribute[name.name='alt']))",
          message: "Give each image an alt text; use alt=\"\" for decoration.",
        },
      ],
    },
  },
]);
