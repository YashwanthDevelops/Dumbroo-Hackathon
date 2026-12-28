import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  base: process.env.VITE_BASE_PATH || "/",
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: loadEnv("development", ".", "CIVITAS_").CIVITAS_API_URL || "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
