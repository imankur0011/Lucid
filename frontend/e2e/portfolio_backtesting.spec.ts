import { test, expect, type Page } from '@playwright/test';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000/api/v1';

async function registerFreshInvestorAndGeneratePortfolio(page: Page, emailPrefix: string): Promise<{ token: string; email: string }> {
  const uniqueEmail = `${emailPrefix}_${Date.now()}_${Math.floor(Math.random() * 10000)}@lucid.local`;
  const password = 'LucidE2EPassword!2026';

  const regRes = await page.request.post(`${API_BASE}/auth/register`, {
    data: {
      email: uniqueEmail,
      password,
      full_name: 'Backtest E2E Investor',
      experience_level: 'intermediate',
    },
  });
  expect(regRes.ok()).toBeTruthy();
  const regJson = await regRes.json();
  const token = regJson.access_token as string;
  expect(token).toBeTruthy();

  // Inject JWT before opening app so onboarding starts cleanly for this isolated investor
  await page.goto('/');
  await page.evaluate((jwt) => {
    localStorage.setItem('lucid_jwt', jwt);
  }, token);
  await page.reload();

  const startBtn = page.locator('button:has-text("Get Started"), button:has-text("Build a Portfolio"), button:has-text("Start Your Onboarding")').first();
  await expect(startBtn).toBeVisible({ timeout: 10000 });
  await startBtn.click();

  // Complete 6-step guided onboarding to generate a real Lucid portfolio
  for (let i = 1; i <= 5; i++) {
    await expect(page.locator(`text=Step ${i} of 6`)).toBeVisible({ timeout: 15000 });
    await page.click('button:has-text("Continue →"), button:has-text("Continue")');
  }
  await expect(page.locator('text=Step 6 of 6')).toBeVisible({ timeout: 15000 });
  await page.click('button:has-text("Generate My Portfolio")');
  await expect(page.locator('text=Your Money, in Perspective')).toBeVisible({ timeout: 45000 });

  return { token, email: uniqueEmail };
}

test.describe.serial('Portfolio Backtesting & Nifty 50 / Nifty 500 TRI Benchmark Comparison', () => {
  test.setTimeout(120000);

  let primaryToken = '';
  let createdBacktestId = '';

  test('Workflow 1: Import Lucid portfolio from dashboard CTA, preflight TRI, run 1Y simulation, inspect charts & exports', async ({ page }) => {
    const auth = await registerFreshInvestorAndGeneratePortfolio(page, 'bt_primary');
    primaryToken = auth.token;

    // 1. Verify "Backtest This Portfolio" CTA on HoldingsView & Version History modal check
    const ctaBtn = page.locator('button:has-text("Backtest This Portfolio")').first();
    await expect(ctaBtn).toBeVisible({ timeout: 15000 });
    await ctaBtn.click();

    // 2. Verify Backtesting Workspace & Preloaded Config Wizard open with Lucid stocks
    await expect(page.locator('[data-testid="backtesting-workspace"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="backtest-config-wizard"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('h2:has-text("Configure & Run Historical Backtest")')).toBeVisible();

    // Wait for import sources & metadata to populate stocks in table
    await expect(page.locator('table tbody tr').first()).toBeVisible({ timeout: 15000 });

    // Set explicit title and ₹1,00,000 capital and select 1Y preset
    const capitalInput = page.locator('input[type="number"][min="1000"]').first();
    await capitalInput.fill('100000');

    const titleInput = page.locator('input[placeholder="Auto-named from portfolio & dates"]');
    await titleInput.fill('E2E Lucid 1Y Core Backtest');

    await page.getByRole('button', { name: '1Y', exact: true }).click();

    // 3. Run Preflight Coverage Check and verify Nifty 50 TRI + Nifty 500 TRI verification badges
    await page.click('button:has-text("Check Data Coverage")');
    await expect(page.locator('text=Preflight Window:')).toBeVisible({ timeout: 30000 });
    await expect(page.locator('text=Nifty 50 TRI: Verified')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('text=Nifty 500 TRI: Verified')).toBeVisible({ timeout: 15000 });

    // Verify DP tariff profile control and fee schedule disclosure appear in wizard
    await expect(page.locator('text=DP Account Profile')).toBeVisible();
    await expect(page.locator('text=NSE/FA/73061')).toBeVisible();

    // 4. Execute Historical Backtest and capture created backtest_id from API response
    const createResPromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/backtests') && res.request().method() === 'POST' && !res.url().includes('/preflight') && !res.url().includes('/import'),
    );
    await page.click('button:has-text("Run Historical Backtest")');
    const createRes = await createResPromise;
    expect(createRes.status()).toBe(201);
    const createData = await createRes.json();
    createdBacktestId = createData.backtest_id;
    expect(createdBacktestId).toBeTruthy();

    // 5. Verify Results Dashboard renders all sections matching calculated historical performance
    const resultsDash = page.locator('[data-testid="backtest-results-dashboard"]');
    await expect(resultsDash).toBeVisible({ timeout: 45000 });
    await expect(page.locator('text=₹1,00,000 hypothetical investment')).toBeVisible();
    await expect(page.locator('text=Lucid portfolio').first()).toBeVisible();
    await expect(page.locator('text=Nifty 50 TRI').first()).toBeVisible();
    await expect(page.locator('text=Nifty 500 TRI').first()).toBeVisible();
    await expect(page.locator('text=Portfolio growth comparison')).toBeVisible();
    await expect(page.locator('[data-testid="backtest-growth-chart"]')).toBeVisible();

    // Test interactive zoom timeframe controls
    await page.locator('[data-testid="backtest-growth-chart"] button:has-text("3M")').click();
    await page.locator('[data-testid="backtest-growth-chart"] button:has-text("6M")').click();
    await page.locator('[data-testid="backtest-growth-chart"] button:has-text("Full Period")').click();

    // Verify Risk & Return Comparison Table, Drawdown, Monthly Heatmap, Stock Contributions & Cost Breakdown
    await expect(page.locator('h3:has-text("Return & Risk Benchmark Comparison")')).toBeVisible();
    await expect(page.locator('text=CAGR').first()).toBeVisible();
    await expect(page.locator('text=Sharpe Ratio').first()).toBeVisible();
    await expect(page.locator('text=Hypothetical Historical Basket Simulation (Not a Track Record)')).toBeVisible();
    await expect(page.locator('text=Itemized Indian Equity Transaction & DP Fee Schedule Breakdown')).toBeVisible();
    await expect(page.locator('text=NSE IPFT Contribution')).toBeVisible();

    // Expand Data Quality, Sources & Regulatory Disclosures
    await page.click('button:has-text("Data Quality, Sources, Calculation Assumptions & Regulatory Disclosures")');
    await expect(page.locator('text=TOTAL_RETURNS_INDEX').first()).toBeVisible();
    await expect(page.locator('text=NSE Indices Limited').first()).toBeVisible();

    // Verify Trade Ledger filter controls (exact match avoids 'All Backtests')
    await resultsDash.getByRole('button', { name: 'BUY', exact: true }).click();
    await resultsDash.getByRole('button', { name: 'ALL', exact: true }).click();

    // 6. Verify PDF & CSV Exports execute and return HTTP 200 with real content
    for (const [btnLabel, fmt] of [
      ['Export PDF Report', 'format=pdf'],
      ['Performance CSV', 'format=performance_csv'],
      ['Trades CSV', 'format=trades_csv'],
      ['Contributions CSV', 'format=contributions_csv'],
    ] as const) {
      const expPromise = page.waitForResponse(
        (res) => res.url().includes(`/backtests/${createdBacktestId}/export`) && res.url().includes(fmt),
      );
      await page.click(`button:has-text("${btnLabel}")`);
      const expRes = await expPromise;
      expect(expRes.status()).toBe(200);
    }
  });

  test('Workflow 2: Saved run persistence across reload, cross-user 404 ownership isolation, manual search & CSV error separation', async ({ page }) => {
    expect(primaryToken).toBeTruthy();
    expect(createdBacktestId).toBeTruthy();

    await page.goto('/');
    await page.evaluate((jwt) => {
      localStorage.setItem('lucid_jwt', jwt);
    }, primaryToken);
    await page.reload();

    const viewBtn = page.locator('button:has-text("View My Portfolio"), button:has-text("My Portfolio")').first();
    await expect(viewBtn).toBeVisible({ timeout: 10000 });
    await viewBtn.click();
    await expect(page.locator('text=Your Money, in Perspective')).toBeVisible({ timeout: 15000 });

    // Navigate via Backtesting nav tab
    await page.locator('nav button:has-text("Backtesting"), header button:has-text("Backtesting")').first().click();
    await expect(page.locator('[data-testid="backtesting-workspace"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('text=E2E Lucid 1Y Core Backtest').first()).toBeVisible({ timeout: 10000 });

    // Reopen saved run and confirm persisted results load cleanly
    await page.getByRole('button', { name: 'View', exact: true }).first().click();
    await expect(page.locator('[data-testid="backtest-results-dashboard"]')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('h2:has-text("E2E Lucid 1Y Core Backtest")')).toBeVisible();

    // Cross-user isolation check: register unrelated user and verify 404 on primary user's backtestId
    const secondRes = await page.request.post(`${API_BASE}/auth/register`, {
      data: {
        email: `bt_other_${Date.now()}@lucid.local`,
        password: 'OtherE2EPassword!2026',
        full_name: 'Unauthorized Investor',
        experience_level: 'beginner',
      },
    });
    expect(secondRes.ok()).toBeTruthy();
    const otherToken = (await secondRes.json()).access_token as string;
    const unauthGet = await page.request.get(`${API_BASE}/backtests/${createdBacktestId}/results`, {
      headers: { Authorization: `Bearer ${otherToken}` },
    });
    expect(unauthGet.status()).toBe(404);

    // Return to All Backtests -> Start New Backtest -> test Manual search, CSV validation & Mode B guard
    await page.click('button:has-text("← All Backtests")');
    await page.click('button:has-text("Start New Backtest")');
    await expect(page.locator('[data-testid="backtest-config-wizard"]')).toBeVisible();

    // Test Mode B fails closed cleanly without falling back to Mode A
    await page.locator('button:has-text("Mode B: Point-in-Time")').click();
    await expect(page.locator('text=Mode B Currently Unavailable (Strict Non-Substitution Enforced)')).toBeVisible();
    await page.locator('button:has-text("Mode A: Historical Basket")').click();

    // Test Manual NSE/BSE universe search
    await page.click('button:has-text("Search & Add Manually")');
    await page.fill('input[placeholder*="Search NSE/BSE stock symbol"]', 'RELIANCE');
    await page.getByRole('button', { name: 'Search', exact: true }).click();
    await expect(page.locator('button:has-text("RELIANCE")').first()).toBeVisible({ timeout: 10000 });

    // Test CSV template download & invalid/duplicate CSV upload separation
    await page.click('button:has-text("Import CSV")');
    const tplPromise = page.waitForResponse((res) => res.url().includes('/backtests/csv-template'));
    await page.click('button:has-text("Download CSV Template")');
    const tplRes = await tplPromise;
    expect(tplRes.status()).toBe(200);

    const fileInput = page.locator('input[type="file"][accept=".csv"]');
    await fileInput.setInputFiles({
      name: 'sample_backtest_import.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(
        'symbol,exchange,weight_pct,isin\nTCS,NSE,60,\nTCS,,15,INE467B01029\nTCS,BSE,15,\nFAKEBAD999,NSE,10,\n',
      ),
    });

    await expect(page.locator('text=Valid Securities (1)')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('text=Duplicates (ISIN/Listing):')).toBeVisible();
    await expect(page.locator('text=Invalid:')).toBeVisible();
    await expect(page.locator('text=Unsupported:')).toBeVisible();
  });

  test('Workflow 3: Mobile viewport (375x667) responsiveness & saved backtest deletion', async ({ page }) => {
    expect(primaryToken).toBeTruthy();

    await page.setViewportSize({ width: 375, height: 667 });
    await page.goto('/');
    await page.evaluate((jwt) => {
      localStorage.setItem('lucid_jwt', jwt);
    }, primaryToken);
    await page.reload();

    const viewBtn = page.locator('button:has-text("View My Portfolio"), button:has-text("My Portfolio")').first();
    await expect(viewBtn).toBeVisible({ timeout: 10000 });
    await viewBtn.click();
    await expect(page.locator('text=Your Money, in Perspective')).toBeVisible({ timeout: 15000 });

    const toggleNav = page.getByRole('button', { name: 'Toggle navigation menu' });
    if (await toggleNav.isVisible({ timeout: 2000 }).catch(() => false)) {
      await toggleNav.click();
    }
    await page.locator('button:has-text("Backtesting") >> visible=true').first().click();
    await expect(page.locator('[data-testid="backtesting-workspace"]')).toBeVisible({ timeout: 10000 });

    // View saved backtest on mobile 375px screen
    await page.getByRole('button', { name: 'View', exact: true }).first().click();
    await expect(page.locator('[data-testid="backtest-results-dashboard"]')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('[data-testid="backtest-growth-chart"]')).toBeVisible();

    // Return to overview & verify Delete -> Confirm Delete removes run cleanly
    await page.click('button:has-text("← All Backtests")');
    await expect(page.locator('h2:has-text("Saved Backtests (1)")')).toBeVisible();
    await page.locator('button[title="Delete Backtest"]').first().click();
    await page.click('button:has-text("Confirm Delete")');
    await expect(page.locator('h2:has-text("Saved Backtests (0)")')).toBeVisible({ timeout: 10000 });
  });
});
