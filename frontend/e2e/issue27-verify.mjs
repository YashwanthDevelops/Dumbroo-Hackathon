import { chromium } from 'playwright';

const BASE_URL = process.env.FRONTEND_URL || 'http://127.0.0.1:5173';
const API_URL = process.env.API_URL || 'http://127.0.0.1:8000';

async function main() {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  try {
    // 1. Verify backend health
    const health = await fetch(`${API_URL}/api/ai/status`);
    if (!health.ok) throw new Error(`Backend not reachable: ${health.status}`);

    // 2. Open frontend and navigate to Verification -> Attack Lab
    await page.goto(BASE_URL, { waitUntil: 'networkidle' });

    // Click "Trust & Review" tab in top navigation
    const verifBtn = page.getByRole('button', { name: /trust & review/i }).first();
    await verifBtn.click();
    await page.waitForTimeout(500);

    // Click Attack Lab subtab inside CivitasVerificationView (last match, not TopBar)
    const attackLabBtn = page.getByRole('button', { name: /attack lab/i }).last();
    await attackLabBtn.click();
    await page.waitForTimeout(500);

    // 3. Click "Run All 3 Together" in Isolated Mission Attack Proof Suite
    const runAllBtn = page.getByRole('button', { name: /run all 3 together/i });
    await runAllBtn.click();

    // Wait for DEFENDED badge and ordinary_workspace_unchanged=true
    await page.getByText('ordinary_workspace_unchanged=true').waitFor({ timeout: 15000 });
    const bodyText = await page.locator('body').innerText();

    const assertions = [
      ['DEFENDED badge rendered', bodyText.includes('DEFENDED')],
      ['Ordinary workspace unchanged', bodyText.includes('ordinary_workspace_unchanged=true')],
      ['Adversaries isolated', bodyText.includes('adversaries_isolated=true')],
      ['Attack 1 Impersonation rendered', bodyText.includes('Attack 1')],
      ['Attack 2 Fabricated Praise rendered', bodyText.includes('Attack 2')],
      ['Attack 3 Bad Work rendered', bodyText.includes('Attack 3')],
      ['Keyless Deterministic label', bodyText.includes('Keyless Deterministic')],
    ];

    const failed = assertions.filter(([, ok]) => !ok);
    for (const [label, ok] of assertions) {
      console.log(`${ok ? 'PASS' : 'FAIL'}: ${label}`);
    }
    if (failed.length > 0) {
      throw new Error(`Browser verification failed: ${failed.map(([l]) => l).join(', ')}`);
    }

    console.log('BROWSER_VERIFICATION_OK');
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
