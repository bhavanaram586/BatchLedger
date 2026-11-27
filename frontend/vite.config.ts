import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      workbox: {
        navigateFallbackDenylist: [/^\/api\//],
      },
      manifest: {
        name: "BatchLedger — Snack Factory ERP",
        short_name: "BatchLedger",
        description: "Production, Stock Ledger, GST Billing & Field Sales PWA",
        theme_color: "#b45309",
        background_color: "#fffbeb",
        display: "standalone",
        start_url: "/",
        icons: []
      }
    })
  ],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_API_PROXY || "http://localhost:8000",
        changeOrigin: true
      }
    }
  }
});
