import { chromium } from "playwright";

const APP_URL = process.env.OPENBOTS_URL ?? "http://127.0.0.1:5173";

function assert(cond, msg) {
  if (!cond) throw new Error(`Assertion failed: ${msg}`);
}

async function main() {
  const browser = await chromium.launch({ headless: true });
  try {
    // 1. Desktop test (1280x800)
    const context = await browser.newContext({
      viewport: { width: 1280, height: 800 },
    });
    const page = await context.newPage();

    let missionPostCount = 0;
    page.on("request", (req) => {
      if (req.method() === "POST" && req.url().endsWith("/api/civitas/missions")) {
        missionPostCount += 1;
      }
    });

    await page.goto(APP_URL, { waitUntil: "networkidle" });

    // Verify Openbots branding and composer auto-focus
    const title = await page.title();
    assert(title === "Openbots", `Expected title 'Openbots', got '${title}'`);

    const composer = page.getByLabel("Mission message composer");
    await composer.waitFor({ state: "visible" });
    const isFocused = await composer.evaluate(
      (el) => document.activeElement === el,
    );
    assert(isFocused, "Composer should be focused on initial load");

    // Verify sidebar bots & groups visible
    await page.getByRole("button", { name: "Groups", exact: true }).click();
    await page.getByText("Research Validation", { exact: true }).first().waitFor({ state: "visible" });
    await page.getByRole("button", { name: "New mission" }).waitFor({ state: "visible" });

    // Empty send -> clarification error
    await page.getByRole("button", { name: "Send" }).click();
    await page.getByRole("alert").waitFor({ state: "visible" });
    assert(missionPostCount === 0, "Empty send must not POST a mission");

    // @mention selection via keyboard
    await composer.fill("Ask @");
    const listbox = page.getByRole("listbox", { name: "Mention a bot or group" });
    await listbox.waitFor({ state: "visible" });
    await page.keyboard.press("Enter");
    const afterMention = await composer.inputValue();
    assert(
      afterMention.includes("@") && afterMention.endsWith(" "),
      `Expected inserted mention, got '${afterMention}'`,
    );

    // Attach fictional sample, preview, then remove
    await page.getByRole("button", { name: "Attach evidence" }).click();
    await page.getByRole("button", { name: /fictional_attendance_sep\.csv/i }).click();
    await page.getByText("Fictional sample").first().waitFor({ state: "visible" });
    await page.getByTitle("Preview attachment").click();
    await page.getByRole("dialog", { name: /Preview fictional_attendance_sep\.csv/i }).waitFor({ state: "visible" });
    await page.getByRole("button", { name: "Close preview" }).click();
    await page.getByRole("button", { name: "Remove fictional_attendance_sep.csv" }).click();

    // Select keyless Local tools via ModelPicker for fast deterministic E2E launch
    const modelTrigger = page.getByRole("button", { name: "Choose model" });
    await modelTrigger.waitFor({ state: "visible" });
    await page.waitForFunction(() => {
      const btn = document.querySelector('button[aria-label="Choose model"]');
      return btn && !btn.textContent?.includes("Finding models");
    });
    await modelTrigger.click();
    await page.getByRole("listbox", { name: "Models" }).getByRole("option", { name: "Local tools" }).click();

    // Failed send preserves draft
    await composer.fill("Verify fictional September attendance 94% and 81% average.");
    let failOnce = true;
    await page.route("**/api/civitas/missions", async (route) => {
      if (failOnce && route.request().method() === "POST") {
        failOnce = false;
        await route.fulfill({
          status: 500,
          contentType: "application/json",
          body: JSON.stringify({ detail: "Simulated network error" }),
        });
      } else {
        await route.continue();
      }
    });

    await page.getByRole("button", { name: "Send" }).click();
    await page.getByRole("alert").waitFor({ state: "visible" });
    const preservedDraft = await composer.inputValue();
    assert(
      preservedDraft.includes("94% and 81%"),
      `Draft should be preserved on failure, got '${preservedDraft}'`,
    );

    // Real mission launch -> exactly 1 new POST
    const postsBeforeLaunch = missionPostCount;
    await page.getByRole("button", { name: "Send" }).click();
    const launchBtn = page.getByRole("button", { name: "Confirm & launch" });
    await launchBtn.or(page.locator("[data-node-card='true']")).first().waitFor({ timeout: 15000 });
    if (await launchBtn.isVisible()) await launchBtn.click();
    await page.waitForFunction(
      () => window.location.search.includes("mission="),
      { timeout: 15000 },
    );
    assert(
      missionPostCount === postsBeforeLaunch + 1,
      `Expected 1 mission POST on send, got ${missionPostCount - postsBeforeLaunch}`,
    );

    // Reload restores stored mission WITHOUT dispatching a new POST
    const postsBeforeReload = missionPostCount;
    await page.reload({ waitUntil: "networkidle" });
    assert(
      page.url().includes("mission="),
      "URL should retain ?mission=<id> after reload",
    );
    assert(
      missionPostCount === postsBeforeReload,
      "Reload must not dispatch a new mission POST",
    );

    // Ctrl+K command palette + Escape restores focus
    await page.getByRole("button", { name: "New mission" }).first().click();
    await composer.focus();
    await page.keyboard.press("Control+k");
    const paletteDialog = page.getByRole("dialog", { name: "Search Openbots" });
    await paletteDialog.waitFor({ state: "visible" });
    await page.keyboard.press("Escape");
    await paletteDialog.waitFor({ state: "hidden" });
    const focusRestored = await composer.evaluate(
      (el) => document.activeElement === el,
    );
    assert(focusRestored, "Escape from Command Palette should restore focus to composer");

    // Settings persistence across reload
    await page.getByRole("button", { name: "Settings" }).first().click();
    const settingsDialog = page.getByRole("dialog", { name: "Openbots Settings" });
    await settingsDialog.waitFor({ state: "visible" });
    await page.getByRole("button", { name: "Appearance" }).click();
    await page.getByRole("listbox", { name: "Appearance" }).getByRole("option", { name: "High contrast" }).click();
    await page.getByRole("button", { name: "Close settings" }).click();

    await page.reload({ waitUntil: "networkidle" });
    const hasContrastClass = await page.evaluate(() =>
      Boolean(document.querySelector(".openbots-theme-contrast")),
    );
    assert(hasContrastClass, "Appearance preference should survive reload");

    // 2. Phone width test (390x844)
    const phoneCtx = await browser.newContext({
      viewport: { width: 390, height: 844 },
    });
    const phonePage = await phoneCtx.newPage();
    await phonePage.goto(APP_URL, { waitUntil: "networkidle" });
    await phonePage.getByLabel("Mission message composer").waitFor({ state: "visible" });
    // Sidebar should be collapsed by default on phone; show-sidebar button visible
    const showSidebarBtn = phonePage.getByRole("button", { name: "Show sidebar" });
    await showSidebarBtn.waitFor({ state: "visible" });
    await showSidebarBtn.click();
    await phonePage.getByLabel("Openbots navigation").waitFor({ state: "visible" });

    console.log("PASS: All Issue #29 Playwright checks succeeded (desktop + phone).");
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error("FAIL:", err);
  process.exit(1);
});
