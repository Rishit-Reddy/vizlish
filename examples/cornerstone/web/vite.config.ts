import { defineConfig } from "vite"

// One self-contained ES module: the Python wrapper inlines it as the
// component's `js`, so it must not code-split or emit side files.
export default defineConfig({
  build: {
    lib: { entry: "src/viewer.ts", formats: ["es"], fileName: () => "viewer.js" },
    rollupOptions: {
      output: { inlineDynamicImports: true },
      // Optional surface-conversion dependency of cornerstone-tools; only
      // loaded on a code path this viewer never takes.
      external: ["@icr/polyseg-wasm"],
    },
    target: "es2022",
  },
  worker: { format: "es", rollupOptions: { external: ["@icr/polyseg-wasm"] } },
})
