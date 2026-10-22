import { defineConfig } from "vite"

// One self-contained ES module, built into the vizlish package as
// viewer-<hash>.js (the hash keeps browsers from serving a stale copy).
export default defineConfig({
  build: {
    outDir: "../lib/vizlish/viewer_dist",
    // `make viewer` removes old builds; the folder's .gitkeep must survive.
    emptyOutDir: false,
    lib: { entry: "src/viewer.ts", formats: ["es"], fileName: () => "viewer.js" },
    rollupOptions: {
      output: { inlineDynamicImports: true, entryFileNames: "viewer-[hash].js" },
      // Optional surface-conversion dependency of cornerstone-tools; only
      // loaded on a code path this viewer never takes.
      external: ["@icr/polyseg-wasm"],
    },
    target: "es2022",
  },
  worker: { format: "es", rollupOptions: { external: ["@icr/polyseg-wasm"] } },
})
