import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
var proxyTarget = "http://127.0.0.1:8000";
export default defineConfig({
    plugins: [react()],
    server: {
        port: 5173,
        strictPort: true,
        proxy: {
            "/auth": proxyTarget,
            "/google_sheets": proxyTarget,
            "/jobs": proxyTarget,
            "/run": proxyTarget,
            "/runs": proxyTarget,
            "/health": proxyTarget,
            "/profiles": proxyTarget,
            "/legacy": proxyTarget
        }
    },
    build: {
        outDir: "dist",
        emptyOutDir: true
    }
});
