// Compatibility entry point for the original Windows reporting command.
const { execFileSync } = require("node:child_process");
const path = require("node:path");
execFileSync(process.env.PYTHON || "python", [path.resolve(__dirname, "../scripts/report.py")],
  { stdio: "inherit" });
