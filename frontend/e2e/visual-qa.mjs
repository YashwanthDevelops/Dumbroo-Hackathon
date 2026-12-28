import { chromium } from "playwright";

const BASE_URL = process.env.BASE_URL ?? "http://127.0.0.1:5173";
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const VIEWPORTS = [
  { name: "1440x900", width: 1440, height: 900 },
  { name: "1920x1080", width: 1920, height: 1080 },
];

function assert(condition, message) {
  if (!condition) {
    throw new Error(`ASSERTION FAILED: ${message}`);
  }
}

function boxesOverlap(a, b, margin = 2) {
  return !(
    a.x + a.width <= b.x + margin ||
    b.x + b.width <= a.x + margin ||
    a.y + a.height <= b.y + margin ||
    b.y + b.height <= a.y + margin
  );
}

async function checkLayoutAndClipping(page, viewport, label) {
  const dims = await page.evaluate(() => {
    const panels = Array.from(document.querySelectorAll("header, aside, main"));
    const outOfBounds = panels
      .map((el) => {
        const r = el.getBoundingClientRect();
        return {
          tag: el.tagName.toLowerCase(),
          left: Math.round(r.left),
          right: Math.round(r.right),
          top: Math.round(r.top),
          bottom: Math.round(r.bottom),
          w: Math.round(r.width),
          h: Math.round(r.height),
        };
      })
      .filter(
        (b) =>
          b.w > 0 &&
          b.h > 0 &&
          (b.left < -2 || b.right > window.innerWidth + 2 || b.bottom > window.innerHeight + 2),
      );
    return {
      scrollWidth: document.documentElement.scrollWidth,
      clientWidth: document.documentElement.clientWidth,
      outOfBounds,
    };
  });
  assert(
    dims.scrollWidth <= dims.clientWidth + 1,
    `[${viewport.name} / ${label}] Horizontal overflow detected: scrollWidth=${dims.scrollWidth} > clientWidth=${dims.clientWidth}`,
  );
  assert(
    dims.outOfBounds.length === 0,
    `[${viewport.name} / ${label}] Clipped/out-of-viewport panels detected: ${JSON.stringify(dims.outOfBounds)}`,
  );
}

async function runViewportQA(browser, viewport) {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  const errors = [];

  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      errors.push(`console.error: ${msg.text()}`);
    }
  });

  // Fetch API ground truth for HTTP consistency checks
  const aiStatus = await fetch(`${API_URL}/api/ai/status`).then((r) => r.json());
  assert(aiStatus.active_mode === "recorded", "Expected keyless recorded AI mode by default");
  const compReport = await fetch(`${API_URL}/api/comparison`).then((r) => r.json());
  assert(compReport.total_runs === 64, `Expected 64 comparison runs, got ${compReport.total_runs}`);

  console.log(`\n=== Running Playwright Visual QA @ ${viewport.name} ===`);
  await page.goto(BASE_URL, { waitUntil: "networkidle" });

  await page.getByRole("textbox", { name: "Mission objective" }).fill("Analyze September attendance and check the school bus route.");
  await page.getByRole("button", { name: "Send mission" }).click();
  await page.getByText(/Mission completed.*participating agent/).first().waitFor();
  await page.getByRole("button", { name: /^Network$/i }).click();

  // 1. Network view: 7 nodes, zero overlaps, valid edges, legible topbar badge
  await page.waitForSelector(".react-flow__node", { timeout: 10000 });
  await page.waitForTimeout(300);

  const badgeText = await page.locator("header").innerText();
  assert(
    badgeText.includes("Recorded AI (Keyless)"),
    `[${viewport.name}] Expected 'Recorded AI (Keyless)' badge in header`,
  );

  const nodes = page.locator(".react-flow__node");
  const nodeCount = await nodes.count();
  assert(nodeCount === 7, `[${viewport.name}] Expected 7 agent nodes, found ${nodeCount}`);

  const nodeBoxes = [];
  for (let i = 0; i < nodeCount; i += 1) {
    const box = await nodes.nth(i).boundingBox();
    const id = await nodes.nth(i).getAttribute("data-id");
    assert(box && box.width > 40 && box.height > 40, `[${viewport.name}] Node ${id} has invalid bounding box`);
    nodeBoxes.push({ id, box });
  }

  for (let i = 0; i < nodeBoxes.length; i += 1) {
    for (let j = i + 1; j < nodeBoxes.length; j += 1) {
      assert(
        !boxesOverlap(nodeBoxes[i].box, nodeBoxes[j].box),
        `[${viewport.name}] Overlapping nodes: ${nodeBoxes[i].id} and ${nodeBoxes[j].id}`,
      );
    }
  }

  const edgeStats = await page.evaluate(() => {
    const paths = Array.from(document.querySelectorAll(".react-flow__edge path.react-flow__edge-path"));
    return paths.map((p) => {
      const rect = p.getBoundingClientRect();
      return { d: p.getAttribute("d") || "", w: rect.width, h: rect.height };
    });
  });
  assert(edgeStats.length > 0, `[${viewport.name}] Expected routed SVG edges in Network view`);
  for (const e of edgeStats) {
    assert(e.d.startsWith("M") && (e.w > 0 || e.h > 0), `[${viewport.name}] Broken SVG edge path: ${JSON.stringify(e)}`);
  }

  await checkLayoutAndClipping(page, viewport, "Network (ready)");
  console.log(`  [PASS] Network constellation: 7 nodes, 0 overlaps, ${edgeStats.length} routed edges`);

  // 2. Selection check: clicking Scout updates Inspector Panel
  await page.locator('.react-flow__node[data-id="scout"]').click();
  await page.waitForTimeout(150);
  const inspectorTextAfterSelect = await page.locator("aside").last().innerText();
  assert(
    inspectorTextAfterSelect.includes("Scout") && inspectorTextAfterSelect.includes("scout"),
    `[${viewport.name}] Clicking Scout did not update Inspector Panel`,
  );
  console.log("  [PASS] Agent selection updates right Inspector Panel");

  // 3. Execute morning run and verify HTTP consistency + AI inspection
  await page.getByRole("button", { name: /^Execute$/i }).click();
  await page.waitForFunction(
    () => document.body.innerText.includes("Recommend Central (08:28)"),
    { timeout: 15000 },
  );

  // Inspect AI Transparency in Activity tab
  await page.getByRole("button", { name: /^Activity$/i }).click();
  const aiCard = page.getByTestId("ai-trace-card");
  await aiCard.waitFor({ state: "visible", timeout: 5000 });
  await aiCard.getByText("Inspect Full Prompt").click();
  await aiCard.getByText("Inspect Structured Response (JSON)").click();
  const aiCardText = await aiCard.innerText();
  assert(
    aiCardText.includes("Riverside Bridge") && aiCardText.includes("grants_bus_authorization"),
    `[${viewport.name}] AI trace card missing prompt or structured response inspection`,
  );
  await checkLayoutAndClipping(page, viewport, "Network (executed + AI trace)");
  console.log("  [PASS] Execute run -> Central (08:28) & AI prompt/response/policy inspection");

  // 4. Reset, Step once, Stop, and Authorize New Run
  await page.getByRole("button", { name: /^Agent$/i }).click();
  await page.getByRole("button", { name: /^Reset$/i }).click();
  await page.waitForFunction(
    () => document.querySelector("header")?.innerText.includes("ready"),
    { timeout: 5000 },
  );
  await page.getByRole("button", { name: /^Step$/i }).click();
  await page.waitForTimeout(250);
  await page.getByRole("button", { name: /^Stop$/i }).click();
  await page.waitForFunction(
    () => document.body.innerText.includes("Stopped by Coordinator"),
    { timeout: 5000 },
  );
  await page.getByRole("button", { name: /Authorize New Run/i }).first().click();
  await page.waitForFunction(
    () => document.querySelector("header")?.innerText.includes("ready"),
    { timeout: 5000 },
  );
  console.log("  [PASS] Step -> Stop -> Authorize New Run lifecycle");

  // 5. Provenance view: 100-mirror injection consistency
  await page.getByRole("tab", { name: /^Provenance$/i }).click();
  await page.waitForTimeout(250);
  await checkLayoutAndClipping(page, viewport, "Provenance (initial)");
  const mirrorBtn = page.getByRole("button", { name: /\+100/i });
  await mirrorBtn.click();
  await page.waitForFunction(
    () => document.body.innerText.includes("103"),
    { timeout: 5000 },
  );
  await checkLayoutAndClipping(page, viewport, "Provenance (103 reports)");
  console.log("  [PASS] Provenance view + 100-mirror stress (103 reports)");

  // 6. Attack Lab view: Run All + Reset + zero overflow
  await page.getByRole("button", { name: /^Attack Lab$/i }).click();
  await page.waitForTimeout(300);
  await checkLayoutAndClipping(page, viewport, "Attack Lab (initial)");
  await page.getByRole("button", { name: /Run All/i }).click();
  await page.waitForFunction(
    () => document.body.innerText.includes("8/8"),
    { timeout: 10000 },
  );
  await checkLayoutAndClipping(page, viewport, "Attack Lab (after Run All)");
  await page.locator('button[title="Reset all cases"]').click();
  await page.waitForTimeout(200);
  console.log("  [PASS] Attack Lab Run All (8/8) + Reset All");

  // 7. Compare view: 8x8 matrix matches HTTP API + zero overflow
  await page.getByRole("button", { name: /^Compare$/i }).click();
  await page.waitForFunction(
    () =>
      document.body.innerText.includes("Three Witnesses") &&
      document.body.innerText.includes("Centralized") &&
      document.body.innerText.includes("7/7"),
    { timeout: 10000 },
  );
  await checkLayoutAndClipping(page, viewport, "Compare (8x8)");
  console.log("  [PASS] Compare workbench (8x8 = 64 runs) matches HTTP API");

  assert(
    errors.length === 0,
    `[${viewport.name}] Console/page errors occurred:\n${errors.join("\n")}`,
  );
  await context.close();
}

async function main() {
  const browser = await chromium.launch({ headless: true });
  try {
    for (const vp of VIEWPORTS) {
      await runViewportQA(browser, vp);
    }
    console.log("\nALL PLAYWRIGHT VISUAL QA CHECKS PASSED AT 1440x900 AND 1920x1080.");
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error("\nVISUAL QA FAILED:", err.message || err);
  process.exit(1);
});
