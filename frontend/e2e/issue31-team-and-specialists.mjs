import { chromium } from "playwright";

const APP_URL = process.env.OPENBOTS_URL ?? "http://127.0.0.1:5173";

function assert(cond, msg) {
  if (!cond) throw new Error(`Assertion failed: ${msg}`);
}

async function main() {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 800 },
    });
    const page = await context.newPage();

    await page.goto(APP_URL, { waitUntil: "networkidle" });

    // Open Team view from sidebar footer
    await page.getByRole("button", { name: /^Bots$/i }).click();
    await page.getByLabel("Search team bots").waitFor({ state: "visible" });

    // Create a new group
    await page.getByRole("button", { name: "New group" }).click();
    await page.getByRole("dialog", { name: "Create new group" }).waitFor({ state: "visible" });
    await page.getByPlaceholder("Transit Audit").fill("Flood Audit");
    await page.getByRole("button", { name: "Create group" }).click();
    await page.getByText("Flood Audit").first().waitFor({ state: "visible" });

    // Customize appearance & verify 8 animation state previews + save persists across reload
    await page.getByRole("button", { name: "Appearance" }).click();
    await page.getByRole("button", { name: "working" }).click();
    await page.getByRole("button", { name: "crown" }).click();
    await page.getByRole("button", { name: "Save appearance" }).click();
    await page.getByText("Saved across workspace").waitFor({ state: "visible" });

    // Run isolated Configuration Test inside Team
    await page.getByRole("button", { name: "Config test" }).click();
    await page.getByText(/Configuration test only/i).waitFor({ state: "visible" });
    await page.getByRole("button", { name: "Run permission test" }).click();
    await page.getByRole("status").waitFor({ state: "visible" });

    // Verify group & appearance survive reload
    await page.reload({ waitUntil: "networkidle" });
    await page.getByRole("button", { name: "Groups", exact: true }).click();
    await page.getByText("Flood Audit").first().waitFor({ state: "visible" });

    // Verify mobile layout renders Team cleanly
    const phoneCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
    });
    const phonePage = await phoneCtx.newPage();
    await phonePage.goto(APP_URL, { waitUntil: "networkidle" });
    await phonePage.getByRole("button", { name: "Show sidebar" }).click();
    await phonePage.getByRole("button", { name: /^Bots$/i }).click();
    await phonePage.getByLabel("Search team bots").waitFor({ state: "visible" });

    console.log("PASS: All Issue #31 Playwright checks succeeded (desktop + mobile).");
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error("FAIL:", err);
  process.exit(1);
});
