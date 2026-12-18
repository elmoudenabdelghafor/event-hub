import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL: process.env.EVENTHUB_URL || "http://127.0.0.1:5173",
    channel: process.platform === "win32" ? "msedge" : "chromium",
  },
});
