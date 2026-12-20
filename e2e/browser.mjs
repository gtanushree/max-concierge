import { execFileSync } from "node:child_process";
import { mkdtempSync, readdirSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { chromium } from "playwright-core";

// SHARED is the address of a shared link, to check that instead of the servers here. Needs DEMO_PASSWORD too.
const SHARED = process.env.SHARED?.replace(/\/$/, "");
export const SITE = SHARED ?? "http://localhost:5180";
export const STORE = SHARED ? `${SHARED}/store` : "http://localhost:5181";
export const API = SHARED ? `${SHARED}/api/account` : "http://localhost:8000/account";
const cookie = SHARED && (await signIn());

async function signIn() {
  const body = new URLSearchParams({ password: process.env.DEMO_PASSWORD });
  const response = await fetch(`${SHARED}/login`, { method: "POST", body, redirect: "manual" });
  const set = response.headers.get("set-cookie");
  if (!set) throw new Error(`Signing in gave ${response.status}`);
  return set.split(";")[0];
}

/** Signs a browser in to the shared link, as the same visitor `api` uses. */
export async function remember(context) {
  if (!SHARED) return;
  const [name, value] = cookie.split("=");
  await context.addCookies([{ name, value, url: SHARED, httpOnly: true, sameSite: "Lax" }]);
}

/** The extension a visitor would download from the shared link, unzipped. */
async function downloadedExtension() {
  const response = await fetch(`${SHARED}/max-extension.zip`, { headers: { cookie } });
  const folder = mkdtempSync(join(tmpdir(), "max-extension-"));
  writeFileSync(join(folder, "it.zip"), Buffer.from(await response.arrayBuffer()));
  execFileSync("unzip", ["-q", "it.zip"], { cwd: folder });
  return join(folder, "max-extension");
}

/** The newest Chromium Playwright has already downloaded. Set CHROMIUM to use another. */
export function chromiumPath() {
  const cache = join(homedir(), "Library/Caches/ms-playwright");
  const newest = readdirSync(cache)
    .filter((d) => /^chromium-\d+$/.test(d))
    .sort()
    .at(-1);
  const app = "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing";
  return process.env.CHROMIUM ?? join(cache, newest, app);
}

/** A fresh browser with the extension installed, and nothing of the user's in it. */
export async function open({ width = 1440, height = 900, scale = 1 } = {}) {
  const extension = SHARED ? await downloadedExtension() : resolve(import.meta.dirname, "../extension");
  const context = await chromium.launchPersistentContext(mkdtempSync(join(tmpdir(), "max-demo-")), {
    executablePath: chromiumPath(),
    headless: false,
    args: ["--headless=new", `--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
    viewport: { width, height },
    deviceScaleFactor: scale,
    timezoneId: "Asia/Kolkata",
    locale: "en-IN",
  });
  await remember(context);
  const page = context.pages()[0] ?? (await context.newPage());
  const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
  return { context, page, worker };
}

export async function api(path, method = "GET", body) {
  const response = await fetch(API + path, {
    method,
    headers: { ...(body && { "Content-Type": "application/json" }), ...(SHARED && { cookie }) },
    body: body && JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`);
  return response.json();
}
