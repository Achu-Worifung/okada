import { defineConfig } from "vitest/config";
import { fileURLToPath } from "node:url";

/**
 * Unit tests over `lib/` only.
 *
 * Not a component or browser test setup, deliberately. What is worth guarding
 * here is the handful of pure functions where a silent wrong answer costs
 * most — which tenant a hostname names, whether a fleet's brand colour is
 * readable, how an error envelope unwraps — and those need no DOM.
 */
export default defineConfig({
  resolve: {
    alias: { "@": fileURLToPath(new URL(".", import.meta.url)) },
  },
  test: {
    include: ["lib/**/*.test.ts"],
    environment: "node",
  },
});
