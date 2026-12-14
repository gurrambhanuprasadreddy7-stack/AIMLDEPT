/**
 * Guard for `npm run dev` inside frontend/.
 *
 * The full platform is started from the project root with `py run.py` on
 * Windows or `python3 run.py` elsewhere (or `npm run dev` there), which starts
 * this Vite server on port 5173. Running
 * `npm run dev` here again while that server is up produces a raw
 * "Port 5173 is already in use" stack trace, so report the running platform
 * and exit cleanly instead.
 *
 * Use `npm run dev:force` to bypass this guard, for example:
 *   npm run dev:force -- --port 5174
 */
import { spawn } from "node:child_process";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const freePortsCommand =
  process.platform === "win32"
    ? "py run.py --stop"
    : "python3 run.py --stop";

function requestedPort() {
  const inline = args.find((arg) => arg.startsWith("--port="));
  if (inline) return Number(inline.split("=", 2)[1]);
  for (let index = 0; index < args.length; index += 1) {
    if ((args[index] === "--port" || args[index] === "-p") && args[index + 1]) {
      return Number(args[index + 1]);
    }
  }
  return 5173;
}

function canBind(port, host) {
  return new Promise((resolve) => {
    const probe = net.createServer();
    probe.unref();
    probe.once("error", () => resolve(false));
    probe.once("listening", () => probe.close(() => resolve(true)));
    probe.listen({ port, host, exclusive: true });
  });
}

async function portInUse(port) {
  // Windows allows a wildcard bind to succeed while another process holds the
  // loopback address, so probe both.
  if (!(await canBind(port, "0.0.0.0"))) return true;
  return !(await canBind(port, "127.0.0.1"));
}

async function reachable(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 1500);
  try {
    const response = await fetch(url, { signal: controller.signal });
    return response.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

function startVite() {
  const vite = path.join(frontendDir, "node_modules", "vite", "bin", "vite.js");
  const child = spawn(process.execPath, [vite, ...args], {
    cwd: frontendDir,
    stdio: "inherit"
  });
  child.on("exit", (code, signal) => {
    process.exitCode = signal ? 1 : code ?? 1;
  });
}

function nextPort(port) {
  return port < 65535 ? port + 1 : port - 1;
}

async function main() {
  const port = requestedPort();
  if (!(await portInUse(port))) {
    startVite();
    return;
  }

  const localUrl = `http://127.0.0.1:${port}`;
  const serving =
    (await reachable(localUrl)) ||
    (await reachable(`http://localhost:${port}`));

  if (!serving) {
    console.error(`Port ${port} is already in use by another process.`);
    console.error(`Stop it with:  ${freePortsCommand}`);
    console.error(`Or use:        npm run dev:force -- --port ${nextPort(port)}`);
    process.exitCode = 1;
    return;
  }

  console.log("");
  if (port === 5173) {
    console.log("The platform is already running - Vite is serving port 5173.");
    console.log("");
    console.log("  Open:  http://127.0.0.1:5173");
    console.log("  API:   http://127.0.0.1:8000/api/docs");
    console.log("");
    console.log("Stop it from the launcher terminal (Ctrl+C) or with:");
    console.log(`  ${freePortsCommand}`);
    console.log("");
    console.log("To run only the frontend on another port:");
    console.log("  npm run dev:force -- --port 5174");
  } else {
    console.log(`A frontend is already running on port ${port}.`);
    console.log("");
    console.log(`  Open:  ${localUrl}`);
    console.log("");
    console.log(
      "Stop it from its terminal (Ctrl+C), or start another frontend on a different port:"
    );
    console.log(`  npm run dev:force -- --port ${nextPort(port)}`);
  }
  console.log("");
  process.exitCode = 0;
}

await main();
