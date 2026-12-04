import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({ root: "/home/amine/Project/AppDrone/frontend", plugins: [react(), tailwindcss()],
  server: { port: 5199, strictPort: true, proxy: { "/api": "http://127.0.0.1:8001" } } });
