import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { brotliCompressSync, gzipSync, constants } from "node:zlib";

const outDir = "../custom_components/local_health/frontend";

// HA serves a .br or .gz file placed next to the original to browsers that accept it.
const precompress = {
  name: "precompress",
  closeBundle() {
    for (const name of readdirSync(outDir).filter((f) => f.endsWith(".js"))) {
      const data = readFileSync(join(outDir, name));
      writeFileSync(join(outDir, `${name}.gz`), gzipSync(data, { level: 9 }));
      writeFileSync(
        join(outDir, `${name}.br`),
        brotliCompressSync(data, { params: { [constants.BROTLI_PARAM_QUALITY]: 11 } }),
      );
    }
  },
};

export default defineConfig({
  plugins: [svelte({ compilerOptions: { css: "injected" } }), precompress],
  // Library mode leaves process.env in dependencies (ECharts), which browsers do not have.
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    outDir,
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
