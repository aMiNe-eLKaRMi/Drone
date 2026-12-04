import { defineConfig } from "vitest/config";

// Unit tests only; browser journeys stay in e2e/ (Playwright).
export default defineConfig({
  test: { include: ["src/**/*.test.ts", "src/**/*.test.tsx"], environment: "node" },
});
