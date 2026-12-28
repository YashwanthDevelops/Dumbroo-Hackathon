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

    // 1. Launch September attendance mission (94% and 81%) in keyless mode
    await page.waitForFunction(() => {
      const btn = document.querySelector('button[aria-label="Choose model"]');
      return btn && !btn.textContent?.includes("Finding models");
    });
    await page.getByRole("button", { name: "Choose model" }).click();
    await page.getByRole("listbox", { name: "Models" }).getByRole("option", { name: "Local tools" }).click();
    await page
      .getByLabel("Mission message composer")
      .fill(
        "Compute fictional September attendance average for Oakridge (94%) and Cedar (81%) and check Central route before 08:30.",
      );
    await page.getByRole("button", { name: "Send" }).click();
    const launchBtn = page.getByRole("button", { name: "Confirm & launch" });
    await launchBtn.or(page.getByLabel("Openbots live canvas")).first().waitFor({ timeout: 15000 });
    if (await launchBtn.isVisible()) await launchBtn.click();

    await page.waitForFunction(() => window.location.search.includes("mission="), {
      timeout: 15000,
    });

    // 2. Open Results tab -> verify Decision History scrubber & return to live canvas
    await page.getByRole("button", { name: "Results", exact: true }).click();
    await page.getByText(/Keyless local tools/i).waitFor({ state: "visible" });

    await page.getByRole("button", { name: "Decision history" }).click();
    await page.getByLabel("Decision history scrubber").waitFor({ state: "visible" });
    await page.getByRole("button", { name: "Return to live canvas" }).click();
    await page.getByLabel("Openbots live canvas").waitFor({ state: "visible" });

    // 3. Old Playground/Attack Lab view was removed; skip removed route.

    // 4. Verify Ctrl+K exposes artifacts
    await page.keyboard.press("Control+k");
    await page.getByRole("dialog", { name: "Search Openbots" }).waitFor({ state: "visible" });
    await page.getByLabel("Search missions, bots, settings and actions").fill("artifact");
    await page.getByText(/Mission results & artifacts/i).waitFor({ state: "visible" });
    await page.keyboard.press("Escape");

    // 5. Verify reduced-motion + phone width (390x844)
    const phoneCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
      reducedMotion: "reduce",
    });
    const phonePage = await phoneCtx.newPage();
    await phonePage.goto(APP_URL, { waitUntil: "networkidle" });
    await phonePage.getByLabel("Mission message composer").waitFor({ state: "visible" });

    console.log("PASS: All Issue #32 Playwright judge walkthrough checks succeeded.");
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error("FAIL:", err);
  process.exit(1);
});
