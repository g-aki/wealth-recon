import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const apiAuthToken = process.env.VITE_API_AUTH_TOKEN || process.env.API_AUTH_TOKEN;

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    allowedHosts: [".test"],
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        ...(apiAuthToken ? { headers: { "X-Wealth-Recon-Token": apiAuthToken } } : {}),
      },
    },
  },
});
