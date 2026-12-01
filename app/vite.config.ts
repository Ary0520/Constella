import { readFileSync } from "node:fs";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { factsJson } from "./src/core/facts";

// Step 12: publish /facts.json (addresses, roles, rules) built from the SAME facts
// data and network config the app uses, so the page and the file never disagree.
function factsFile(): Plugin {
  return {
    name: "constella-facts-json",
    generateBundle() {
      const cfg = JSON.parse(readFileSync("config.testnet.json", "utf8"));
      this.emitFile({ type: "asset", fileName: "facts.json", source: JSON.stringify(factsJson(cfg), null, 2) });
    },
  };
}

// The repo lives on a Windows drive under WSL (/mnt/...): file events do not
// reach Linux, so the dev server polls (same as the console).
export default defineConfig({
  plugins: [react(), factsFile()],
  test: { globals: true },
  server: { port: 5180, strictPort: true, watch: { usePolling: true, interval: 500 } },
} as any);
