import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

const backend = "http://127.0.0.1:8020";

export default defineConfig({
  plugins: [vue()],
  server: { proxy: { "/api": backend, "/mcp": backend } },
});
