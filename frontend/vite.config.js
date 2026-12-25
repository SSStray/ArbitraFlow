import { defineConfig } from "vite";

const backend = "http://127.0.0.1:8020";
export default defineConfig({
  server: { proxy: { "/api": backend, "/mcp": backend } },
});
