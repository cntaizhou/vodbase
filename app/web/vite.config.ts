import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8765",
      "/media": "http://127.0.0.1:8765",
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/tdesign-vue-next") || id.includes("node_modules/tdesign-icons-vue-next")) {
            return "vendor-tdesign";
          }
          if (id.includes("node_modules/@google/model-viewer") || id.includes("node_modules/three/")) {
            return "vendor-model3d";
          }
          if (id.includes("node_modules/@vue-flow") || id.includes("node_modules/@tanstack") || id.includes("node_modules/embla-carousel")) {
            return "vendor-flow";
          }
          if (id.includes("node_modules/vue") || id.includes("node_modules/@vue") || id.includes("node_modules/vue-router") || id.includes("node_modules/@number-flow") || id.includes("node_modules/number-flow") || id.includes("node_modules/vue-sonner")) {
            return "vendor-vue";
          }
          return undefined;
        },
      },
    },
  },
});
