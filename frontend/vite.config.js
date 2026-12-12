import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

export default defineConfig({
  plugins: [svelte({ compilerOptions: { css: "injected" } })],
  // Library mode leaves process.env in dependencies (ECharts), which browsers do not have.
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    outDir: "../custom_components/local_health/frontend",
    emptyOutDir: true,
    target: "es2022",
    minify: true,
    rolldownOptions: { output: { minify: true } },
    lib: {
      entry: "src/main.js",
      formats: ["es"],
      fileName: () => "local-health-panel.js",
    },
  },
});
