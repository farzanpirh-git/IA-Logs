import { defineConfig } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTypescript,
  {
    files: ["src/{app,components}/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: [
                "@/mocks",
                "**/mocks/**",
                "@/lib/http-client",
                "**/lib/http-client*",
              ],
              message: "Read data through src/services.",
            },
          ],
        },
      ],
    },
  },
]);
