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

    // Launch a real keyless mission from Home -> should open Split live canvas
    await page.waitForFunction(() => {
      const btn = document.querySelector('button[aria-label="Choose model"]');
      return btn && !btn.textContent?.includes("Finding models");
    });
    await page.getByRole("button", { name: "Choose model" }).click();
    await page.getByRole("listbox", { name: "Models" }).getByRole("option", { name: "Local tools" }).click();
    await page
      .getByLabel("Mission message composer")
      .fill("Check fictional September attendance 94% and 81% and Central route.");
    await page.getByRole("button", { name: "Send" }).click();

    const launch = page.getByRole("button", { name: "Confirm & launch" });
    await launch.or(page.getByLabel("Openbots live canvas")).first().waitFor();
    if (await launch.isVisible()) await launch.click();
    await page.waitForFunction(() => window.location.search.includes("mission="), {
      timeout: 15000,
    });

    // Verify Split view is active with live canvas + right panel
    await page.getByLabel("Openbots live canvas").waitFor({ state: "visible" });
    const nodes = page.locator("[data-node-card='true']");
    await nodes.first().waitFor({ state: "visible" });
    const initialNodeCount = await nodes.count();
    assert(initialNodeCount >= 2, `Expected >= 2 graph nodes, got ${initialNodeCount}`);

    await page.getByLabel("Present mission").click();
    await page.locator('[data-presenting="true"]').waitFor();
    await page.keyboard.press("Escape");
    await page.locator('[data-presenting="false"]').waitFor();

    // Type a follow-up draft, switch Split -> Canvas -> Chat -> Split, verify draft preserved
    const followUp = page.getByLabel("Mission follow-up composer");
    await followUp.fill("Keep this draft across views");
    const layoutGroup = page.getByRole("group", { name: "Workspace layout" });
    await layoutGroup.getByRole("button", { name: "Canvas" }).click();
    await layoutGroup.getByRole("button", { name: "Conversation" }).click();
    assert(
      (await followUp.inputValue()) === "Keep this draft across views",
      "Follow-up draft should be preserved in Chat view",
    );
    await layoutGroup.getByRole("button", { name: "Split view" }).click();
    assert(
      (await followUp.inputValue()) === "Keep this draft across views",
      "Follow-up draft should be preserved returning to Split view",
    );

    // Click a node -> Inspector opens with status & task
    await nodes.first().click();
    await page.getByText("Status").first().waitFor({ state: "visible" });

    // Zoom in suspends Follow
    const followBtn = page.getByRole("button", { name: "Follow", exact: true });
    assert(
      (await followBtn.getAttribute("aria-pressed")) === "true",
      "Follow should start enabled",
    );
    await page.getByRole("button", { name: "Zoom in" }).click();
    assert(
      (await followBtn.getAttribute("aria-pressed")) === "false",
      "Manual zoom should suspend Follow",
    );

    // Accessible list view toggle
    await page.getByRole("button", { name: "Accessible list view" }).click();
    await page.getByRole("list", { name: "Mission nodes list" }).waitFor({ state: "visible" });
    await page.getByRole("button", { name: "Back to canvas" }).click();

    // Pause -> Resume
    await page.getByRole("button", { name: "Pause" }).click();
    await page.getByRole("button", { name: "Resume" }).waitFor({ state: "visible" });
    await page.getByRole("button", { name: "Resume" }).click();
    await page.getByRole("button", { name: "Pause" }).waitFor({ state: "visible" });

    // Stop requires confirmation modal -> terminal Stopped state survives reload
    await page.getByRole("button", { name: "Stop" }).click();
    await page.getByRole("dialog", { name: "Confirm stop mission" }).waitFor({ state: "visible" });
    await page.getByRole("button", { name: "Confirm Stop" }).click();
    await page.locator(".mission-status").filter({ hasText: /^stopped$/i }).waitFor({ state: "visible" });
    assert(
      await page.getByLabel("Mission follow-up composer").isDisabled(),
      "Follow-up composer should be disabled when mission is stopped",
    );

    // Reload -> stays Stopped with no duplicate nodes
    await page.reload({ waitUntil: "networkidle" });
    await page.locator(".mission-status").filter({ hasText: /^stopped$/i }).waitFor({ state: "visible" });
    assert(
      await page.getByLabel("Mission follow-up composer").isDisabled(),
      "Follow-up composer should remain disabled after reload",
    );
    const afterReloadCount = await page.locator("[data-node-card='true']").count();
    assert(
      afterReloadCount === initialNodeCount,
      `Expected no duplicate nodes after reload (${initialNodeCount}), got ${afterReloadCount}`,
    );

    console.log("PASS: All Issue #30 Playwright checks succeeded.");
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error("FAIL:", err);
  process.exit(1);
});
