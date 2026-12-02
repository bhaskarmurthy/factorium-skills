import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

interface ExecResult {
  stdout: string;
  stderr: string;
  code: number;
  killed?: boolean;
  truncated?: boolean;
}

interface ExtensionUI {
  notify: (message: string, level?: "info" | "warning" | "error") => void;
  setStatus?: (key: string, text?: string) => void;
}

interface ExtensionContext {
  cwd?: string;
  ui: ExtensionUI;
}

interface CommandOptions {
  description: string;
  handler: (args: string, ctx: ExtensionContext) => Promise<void> | void;
}

interface ExtensionAPI {
  registerCommand: (name: string, opts: CommandOptions) => void;
  exec: (
    command: string,
    args: string[],
    options?: { cwd?: string; timeout?: number },
  ) => Promise<ExecResult>;
  on?: (
    event: string,
    handler: (event: unknown, ctx: ExtensionContext) => Promise<void> | void,
  ) => void;
}

const HERE = dirname(fileURLToPath(import.meta.url));
const CLI_PATH = resolve(HERE, "..", "skills", "factorium", "scripts", "factorium.py");

function resolveFdir(ctx: ExtensionContext): string | null {
  const cwd = ctx.cwd || process.cwd();
  const candidate = join(cwd, ".factorium");
  return existsSync(join(candidate, "config.yaml")) ? candidate : null;
}

function requireWorkspace(ctx: ExtensionContext): boolean {
  if (resolveFdir(ctx)) return true;
  ctx.ui.notify(
    "Factorium is not initialized in this repo (.factorium/config.yaml not found). Run /factorium-init or ask Pi to initialize Factorium.",
    "warning",
  );
  return false;
}

async function runFactorium(
  pi: ExtensionAPI,
  ctx: ExtensionContext,
  args: string[],
): Promise<ExecResult> {
  const cwd = ctx.cwd || process.cwd();
  const fdir = resolveFdir(ctx);
  const fullArgs = [CLI_PATH, ...args];
  if (fdir && !args.includes("--dir")) {
    fullArgs.push("--dir", fdir);
  }
  return pi.exec("python3", fullArgs, { cwd, timeout: 15000 });
}

async function refreshStatus(pi: ExtensionAPI, ctx: ExtensionContext): Promise<void> {
  if (!ctx.ui.setStatus) return;
  const fdir = resolveFdir(ctx);
  if (!fdir) {
    ctx.ui.setStatus("factorium", undefined);
    return;
  }
  try {
    const res = await runFactorium(pi, ctx, ["status", "--json"]);
    if (res.code !== 0) return;
    const data = JSON.parse(res.stdout) as {
      project?: string;
      work_orders?: { total?: number; by_status?: Record<string, number> };
    };
    const total = data.work_orders?.total ?? 0;
    const done = data.work_orders?.by_status?.completed ?? 0;
    ctx.ui.setStatus(
      "factorium",
      `Factorium: ${data.project || "workspace"} (${done}/${total} WOs)`,
    );
  } catch {
    // Ignore status errors in non-Factorium or partially initialized workspaces
  }
}

export default function factoriumExtension(pi: ExtensionAPI): void {
  pi.on?.("session_start", async (_event, ctx) => {
    await refreshStatus(pi, ctx);
  });

  pi.registerCommand("factorium-init", {
    description: "Initialize a .factorium/ Software Factory workspace in the current repo",
    handler: async (args, ctx) => {
      const cwd = ctx.cwd || process.cwd();
      const targetDir = join(cwd, ".factorium");
      const initArgs = ["init", "--dir", targetDir];
      if (args.trim()) {
        initArgs.push("--name", args.trim());
      }
      const res = await runFactorium(pi, ctx, initArgs);
      ctx.ui.notify(
        (res.stdout || res.stderr || "Initialized .factorium/").trim(),
        res.code === 0 ? "info" : "error",
      );
      await refreshStatus(pi, ctx);
    },
  });

  pi.registerCommand("factorium-status", {
    description: "Show .factorium/ Software Factory workspace status",
    handler: async (_args, ctx) => {
      if (!requireWorkspace(ctx)) return;
      const res = await runFactorium(pi, ctx, ["status"]);
      ctx.ui.notify(
        (res.stdout || res.stderr || "No output").trim(),
        res.code === 0 ? "info" : "error",
      );
      await refreshStatus(pi, ctx);
    },
  });

  pi.registerCommand("factorium-validate", {
    description: "Validate .factorium/ knowledge graph and code_links",
    handler: async (args, ctx) => {
      if (!requireWorkspace(ctx)) return;
      const extra = args.trim() ? args.trim().split(/\s+/) : ["--check-code-links"];
      const res = await runFactorium(pi, ctx, ["validate", ...extra]);
      ctx.ui.notify(
        (res.stdout || res.stderr || "Validation finished").trim(),
        res.code === 0 ? "info" : "error",
      );
      await refreshStatus(pi, ctx);
    },
  });

  pi.registerCommand("factorium-doctor", {
    description: "Run Factorium environment, git hooks, CI, and multi-repo diagnostics",
    handler: async (_args, ctx) => {
      const res = await runFactorium(pi, ctx, ["doctor"]);
      ctx.ui.notify(
        (res.stdout || res.stderr || "Doctor finished").trim(),
        res.code === 0 ? "info" : "warning",
      );
    },
  });

  pi.registerCommand("factorium-dashboard", {
    description: "Generate self-contained offline .factorium/dashboard.html",
    handler: async (_args, ctx) => {
      if (!requireWorkspace(ctx)) return;
      const res = await runFactorium(pi, ctx, ["dashboard"]);
      ctx.ui.notify(
        (res.stdout || res.stderr || "Dashboard generated").trim(),
        res.code === 0 ? "info" : "error",
      );
    },
  });

  pi.registerCommand("factorium-diff", {
    description: "Map changed files to impacted Blueprints and Requirements",
    handler: async (args, ctx) => {
      if (!requireWorkspace(ctx)) return;
      const extra = args.trim() ? args.trim().split(/\s+/) : [];
      const res = await runFactorium(pi, ctx, ["diff-links", ...extra]);
      ctx.ui.notify(
        (res.stdout || res.stderr || "Diff mapping finished").trim(),
        res.code === 0 ? "info" : "error",
      );
    },
  });
}
