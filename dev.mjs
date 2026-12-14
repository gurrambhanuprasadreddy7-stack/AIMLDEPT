/**
 * Cross-platform `npm run dev` launcher for the project root.
 *
 * The backend is Python, so this script only finds a usable Python interpreter
 * and forwards to run.py. Frontend-only npm commands live in frontend/; the
 * full platform (executor, API, and Vite) is started by run.py.
 *
 * If the platform is already running, report its URLs instead of starting a
 * second copy and failing with EADDRINUSE errors.
 */
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const rootDir = path.dirname(fileURLToPath(import.meta.url));
const runPy = path.join(rootDir, "run.py");
const forwardedArgs = process.argv.slice(2);

const FRONTEND_URL = "http://127.0.0.1:5173";
// Vite may bind `localhost` on IPv6 only, so probe both loopback addresses.
const FRONTEND_URLS = [FRONTEND_URL, "http://localhost:5173"];
const API_URL = "http://127.0.0.1:8000";
// Older builds of the API do not expose /health, but always serve the docs.
const HEALTH_URLS = [`${API_URL}/health`, `${API_URL}/api/docs`];

async function reachable(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 2000);
  try {
    const response = await fetch(url, { signal: controller.signal });
    return response.ok;
  } catch {
    return false;
  } finally {
    // Clear the timer so no pending handle keeps the process alive.
    clearTimeout(timer);
  }
}

async function anyReachable(urls) {
  const results = await Promise.all(urls.map(reachable));
  return results.some(Boolean);
}

function findPython() {
  const candidates =
    process.platform === "win32" ? ["py", "python"] : ["python3", "python"];
  for (const candidate of candidates) {
    const probe = spawnSync(candidate, ["--version"], { stdio: "ignore" });
    if (probe.status === 0) return candidate;
  }
  return null;
}

function runPython() {
  const python = findPython();
  if (!python) {
    console.error("Python 3.10+ was not found on PATH.");
    console.error("Install it from https://www.python.org/downloads/ and retry.");
    return 1;
  }

  console.log("Starting the full platform via run.py ...");
  const result = spawnSync(python, [runPy, ...forwardedArgs], {
    cwd: rootDir,
    stdio: "inherit"
  });
  return result.status ?? 1;
}

async function main() {
  // Forward explicit actions such as --check, --stop, and --restart to run.py
  // even when the platform is already up.
  if (forwardedArgs.length > 0) return runPython();

  const [frontendUp, apiUp] = await Promise.all([
    anyReachable(FRONTEND_URLS),
    anyReachable(HEALTH_URLS)
  ]);

  if (frontendUp && apiUp) {
    console.log("");
    console.log("The platform is already running - nothing else to start.");
    console.log("");
    console.log(`  This computer:   ${FRONTEND_URL}`);
    console.log("  API docs:        http://127.0.0.1:8000/api/docs");
    console.log("");
    console.log("If those URLs belong to an old copy of the project, stop it first:");
    console.log("  py run.py --stop            (Windows)");
    console.log("  python3 run.py --stop       (Linux/macOS)");
    console.log("");
    return 0;
  }

  if (frontendUp || apiUp) {
    console.error("");
    console.error("Only part of the platform is running.");
    console.error(`  Frontend ${FRONTEND_URL}: ${frontendUp ? "up" : "down"}`);
    console.error(`  API ${API_URL}: ${apiUp ? "up" : "down"}`);
    console.error("");
    console.error("Stop the remaining service automatically with:");
    console.error("  py run.py --stop            (Windows)");
    console.error("  python3 run.py --stop       (Linux/macOS)");
    return 1;
  }

  return runPython();
}

// Set the exit code instead of calling process.exit(), which can trip a libuv
// assertion on Windows when fetch handles are still closing.
process.exitCode = await main();
