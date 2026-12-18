import { defineConfig } from "vite";

export default defineConfig({
  // Relative paths so the build works from any sub-path (e.g. GitHub Pages).
  base: "./",
  build: { target: "es2022" },
});
