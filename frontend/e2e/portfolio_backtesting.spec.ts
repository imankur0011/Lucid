/**
 * Playwright E2E spec covering portfolio backtesting against Nifty 50 TRI and Nifty 500 TRI benchmarks.
 * Validates preflight checks, historical simulations, charts, exports, and run management.
 */
import { test, expect, type Page } from '@playwright/test';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000/api/v1';

/** Registers an isolated investor account, injects its JWT, and completes onboarding to create a portfolio. */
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
    await expect(page.locator('h1:has-text("Configure & Run Historical Backtest")')).toBeVisible();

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

    // Test interactive zoom timeframe controls: both valuations/returns and curve rebasing update per window
    const chartBox = page.locator('[data-testid="backtest-growth-chart"]');
    const fullLucidVal = await chartBox.locator('[data-testid="growth-lucid-value"]').innerText();
    const fullLucidRet = await chartBox.locator('[data-testid="growth-lucid-return"]').innerText();
    expect(fullLucidVal).toContain('₹');
    expect(fullLucidRet).toMatch(/₹.*%/);

    // Parses the starting or ending Y coordinate from an SVG path string.
    const parseSvgEndpointY = (d: string | null, which: 'start' | 'end'): number => {
      expect(d).toBeTruthy();
      const cmds = (d || '').trim().split(/\s+/);
      const target = which === 'start' ? cmds[0] : cmds[cmds.length - 1];
      const coords = target.replace(/^[ML]/, '').split(',');
      return Number.parseFloat(coords[1]);
    };

    await chartBox.locator('button:has-text("6M")').click();
    const val6M = await chartBox.locator('[data-testid="growth-lucid-value"]').innerText();
    const ret6M = await chartBox.locator('[data-testid="growth-lucid-return"]').innerText();
    expect(val6M).not.toBe(fullLucidVal);
    expect(ret6M).not.toBe(fullLucidRet);

    // All series in a rebased 6M sub-window must originate at the same normalized initial-capital Y coordinate
    const lucidStart6M = parseSvgEndpointY(await chartBox.locator('svg path[stroke="#16A34A"]').getAttribute('d'), 'start');
    const n50Start6M = parseSvgEndpointY(await chartBox.locator('svg path[stroke="#2563EB"]').getAttribute('d'), 'start');
    const n500Start6M = parseSvgEndpointY(await chartBox.locator('svg path[stroke="#D97706"]').getAttribute('d'), 'start');
    expect(Math.abs(lucidStart6M - n50Start6M)).toBeLessThan(0.5);
    expect(Math.abs(lucidStart6M - n500Start6M)).toBeLessThan(0.5);

    await chartBox.locator('button:has-text("3M")').click();
    const val3M = await chartBox.locator('[data-testid="growth-lucid-value"]').innerText();
    const ret3M = await chartBox.locator('[data-testid="growth-lucid-return"]').innerText();
    expect(val3M).not.toBe(fullLucidVal);
    expect(ret3M).not.toBe(fullLucidRet);

    await chartBox.locator('button:has-text("Full Period")').click();
    await expect(chartBox.locator('[data-testid="growth-lucid-value"]')).toHaveText(fullLucidVal);

    // Verify Monthly Rebalancing Activity & Holdings Breakdown renders real cycles & expandable per-stock actions
    const rbSection = page.locator('[data-testid="backtest-rebalancing-section"]');
    await expect(rbSection).toBeVisible();
    await expect(rbSection.locator('text=Periodic Rebalancing Activity (MONTHLY)')).toBeVisible();
    const rbCyclesText = await rbSection.locator('[data-testid="rebalance-cycles-count"]').innerText();
    expect(Number.parseInt(rbCyclesText, 10)).toBeGreaterThanOrEqual(6);
    await expect(rbSection.locator('[data-testid="rebalance-initial-added"]')).toBeVisible();
    await expect(rbSection.locator('[data-testid="rebalance-new-added-count"]')).toBeVisible();
    await expect(rbSection.locator('[data-testid="rebalance-bought-summary"]')).toBeVisible();
    await expect(rbSection.locator('[data-testid="rebalance-sold-summary"]')).toBeVisible();
    await expect(rbSection.locator('[data-testid="rebalance-held-summary"]')).toBeVisible();

    await rbSection.getByRole('button', { name: 'Details', exact: true }).first().click();
    await expect(rbSection.locator('th:has-text("Shares (Before → After)")')).toBeVisible();
    await expect(rbSection.locator('th:has-text("Delta Qty")')).toBeVisible();
    await rbSection.getByRole('button', { name: 'Include Day 0 Initial Allocation' }).click();
    await expect(rbSection.getByText('Day 0 Init', { exact: true })).toBeVisible();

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
    await expect(page.locator('h1:has-text("E2E Lucid 1Y Core Backtest")')).toBeVisible();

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

  test('Workflow 4: Sub-period zoom rebases INR returns & places negative-return curves below positive benchmarks', async ({ page }) => {
    expect(primaryToken).toBeTruthy();

    const syntheticId = '11111111-2222-4333-8444-555555555555';
    const syntheticPoints = [
      { trade_date: '2021-11-30', portfolio_value: 100000, cash_balance: 500, invested_equity_value: 99500, cumulative_dividends: 0, cumulative_costs: 100, nifty50_tri_value: 100000, nifty500_tri_value: 100000, portfolio_drawdown_pct: 0, nifty50_drawdown_pct: 0, nifty500_drawdown_pct: 0 },
      { trade_date: '2023-11-28', portfolio_value: 179134.31, cash_balance: 2000, invested_equity_value: 177134.31, cumulative_dividends: 1200, cumulative_costs: 300, nifty50_tri_value: 119937.03, nifty500_tri_value: 123738.01, portfolio_drawdown_pct: 0, nifty50_drawdown_pct: 0, nifty500_drawdown_pct: 0 },
      { trade_date: '2025-11-27', portfolio_value: 360403.50, cash_balance: 5000, invested_equity_value: 355403.50, cumulative_dividends: 3400, cumulative_costs: 600, nifty50_tri_value: 161941.73, nifty500_tri_value: 170269.45, portfolio_drawdown_pct: -2.5, nifty50_drawdown_pct: -1.1, nifty500_drawdown_pct: -1.4 },
      { trade_date: '2026-05-29', portfolio_value: 317752.22, cash_balance: 6000, invested_equity_value: 311752.22, cumulative_dividends: 4100, cumulative_costs: 720, nifty50_tri_value: 145899.76, nifty500_tri_value: 161542.13, portfolio_drawdown_pct: -25.18, nifty50_drawdown_pct: -10.2, nifty500_drawdown_pct: -8.9 },
      { trade_date: '2026-08-28', portfolio_value: 337936.25, cash_balance: 7000, invested_equity_value: 330936.25, cumulative_dividends: 4400, cumulative_costs: 780, nifty50_tri_value: 150701.72, nifty500_tri_value: 168566.23, portfolio_drawdown_pct: -10.5, nifty50_drawdown_pct: -7.1, nifty500_drawdown_pct: -3.2 },
      { trade_date: '2026-11-27', portfolio_value: 346857.77, cash_balance: 7502, invested_equity_value: 339355.77, cumulative_dividends: 4800, cumulative_costs: 850, nifty50_tri_value: 159804.10, nifty500_tri_value: 171785.85, portfolio_drawdown_pct: -6.1, nifty50_drawdown_pct: -2.2, nifty500_drawdown_pct: -0.5 },
    ];

    await page.route(`**/api/v1/backtests`, async (route) => {
      if (route.request().method() !== 'GET') return route.continue();
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          backtests: [
            {
              backtest_id: syntheticId,
              title: 'Rebased Window Regression Test',
              simulation_mode: 'MODE_A_RETROSPECTIVE_BASKET',
              initial_capital: 100000,
              holdings_count: 5,
              requested_start_date: '2021-11-30',
              requested_end_date: '2026-11-27',
              effective_start_date: '2021-11-30',
              effective_end_date: '2026-11-27',
              rebalance_frequency: 'QUARTERLY',
              portfolio_return_pct: 246.86,
              nifty50_tri_return_pct: 59.8,
              nifty500_tri_return_pct: 71.79,
              status: 'completed',
              created_at: '2026-11-30T10:00:00Z',
            },
          ],
        }),
      });
    });

    await page.route(`**/api/v1/backtests/${syntheticId}/results`, async (route) => {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          backtest_id: syntheticId,
          title: 'Rebased Window Regression Test',
          backtest_mode: 'MODE_A_HISTORICAL_BASKET',
          simulation_mode: 'MODE_A_RETROSPECTIVE_BASKET',
          status: 'completed',
          initial_capital: 100000,
          effective_start_date: '2021-11-30',
          effective_end_date: '2026-11-27',
          rebalance_frequency: 'QUARTERLY',
          broker_profile: 'zerodha_delivery',
          config: {
            rebalance_frequency: 'QUARTERLY',
            broker_profile_id: 'zerodha_delivery',
            dp_account_type: 'standard',
            fee_schedule_version: 'IN_COST_MODEL_2026_03_01',
            risk_free_rate_pct: 7.0,
          },
          summary_metrics: {
            initial_value: 100000,
            final_value: 346857.77,
            total_pnl: 246857.77,
            total_return_pct: 246.86,
            gross_return_pct: 247.02,
            cagr_pct: 28.3,
            annualized_volatility_pct: 21.58,
            max_drawdown_pct: 25.18,
            max_drawdown_peak_date: '2025-11-27',
            max_drawdown_trough_date: '2026-05-29',
            sharpe_ratio: 0.99,
            sortino_ratio: 1.32,
            calmar_ratio: 1.12,
            beta_nifty50_tri: 0.94,
            alpha_nifty50_tri_pct: 18.2,
            beta_nifty500_tri: 0.92,
            alpha_nifty500_tri_pct: 16.85,
            excess_return_vs_nifty50_tri_pct: 187.06,
            excess_return_vs_nifty500_tri_pct: 175.07,
            excess_cagr_vs_nifty500_tri_pct: 16.85,
            cash_balance_final: 7502,
            reconciliation_diff_inr: 0,
            trading_days: syntheticPoints.length,
            trading_days_count: syntheticPoints.length,
          },
          benchmark_metrics: {
            nifty50_tri: { initial_value: 100000, final_value: 159804.1, total_return_pct: 59.8, cagr_pct: 9.83, annualized_volatility_pct: 14.2, max_drawdown_pct: 12.1, sharpe_ratio: 0.52 },
            nifty500_tri: { initial_value: 100000, final_value: 171785.85, total_return_pct: 71.79, cagr_pct: 11.45, annualized_volatility_pct: 15.1, max_drawdown_pct: 13.4, sharpe_ratio: 0.61 },
          },
          returns_breakdown: { monthly_grid: [], best_month: null, worst_month: null },
          transaction_summary: {},
          data_quality: { warnings: [] },
          disclosures: [],
        }),
      });
    });

    await page.route(`**/api/v1/backtests/${syntheticId}/equity-curve`, async (route) => {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ backtest_id: syntheticId, initial_capital: 100000, points: syntheticPoints }),
      });
    });

    await page.route(`**/api/v1/backtests/${syntheticId}/trades`, async (route) => {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ backtest_id: syntheticId, trades: [] }) });
    });

    await page.route(`**/api/v1/backtests/${syntheticId}/contributions`, async (route) => {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ backtest_id: syntheticId, contributions: [], sector_contributions: [] }) });
    });

    await page.goto('/');
    await page.evaluate((jwt) => {
      localStorage.setItem('lucid_jwt', jwt);
    }, primaryToken);
    await page.reload();

    const viewBtn = page.locator('button:has-text("View My Portfolio"), button:has-text("My Portfolio")').first();
    await expect(viewBtn).toBeVisible({ timeout: 10000 });
    await viewBtn.click();
    await expect(page.locator('text=Your Money, in Perspective')).toBeVisible({ timeout: 15000 });

    await page.locator('nav button:has-text("Backtesting"), header button:has-text("Backtesting")').first().click();
    await expect(page.locator('text=Rebased Window Regression Test')).toBeVisible({ timeout: 10000 });
    await page.getByRole('button', { name: 'View', exact: true }).first().click();

    const chartBox = page.locator('[data-testid="backtest-growth-chart"]');
    await expect(chartBox).toBeVisible({ timeout: 10000 });

    // Full Period displays original end values
    await expect(chartBox.locator('[data-testid="growth-lucid-value"]')).toHaveText('₹3,46,857.77');
    await expect(chartBox.locator('[data-testid="growth-lucid-return"]')).toContainText('+246.86%');

    // Switching to 1Y where Lucid is -3.76%, N50 is -1.32%, N500 is +0.89%
    await chartBox.locator('button:has-text("1Y")').click();
    await expect(chartBox.locator('[data-testid="growth-lucid-value"]')).toHaveText('₹96,241.51');
    await expect(chartBox.locator('[data-testid="growth-lucid-return"]')).toHaveText('-₹3,758.49 (-3.76%)');
    await expect(chartBox.locator('[data-testid="growth-n50-value"]')).toHaveText('₹98,680.00');
    await expect(chartBox.locator('[data-testid="growth-n50-return"]')).toHaveText('-₹1,320.00 (-1.32%)');
    await expect(chartBox.locator('[data-testid="growth-n500-value"]')).toHaveText('₹1,00,890.59');
    await expect(chartBox.locator('[data-testid="growth-n500-return"]')).toHaveText('+₹890.59 (+0.89%)');

    // Verify SVG coordinates place negative -3.76% Lucid BELOW -1.32% N50 and +0.89% N500 (larger Y = lower on screen)
    const parseEndY = (d: string | null): number => {
      const parts = (d || '').trim().split(/\s+/);
      return Number.parseFloat(parts[parts.length - 1].replace(/^[ML]/, '').split(',')[1]);
    };
    const yEndLucid = parseEndY(await chartBox.locator('svg path[stroke="#16A34A"]').getAttribute('d'));
    const yEndN50 = parseEndY(await chartBox.locator('svg path[stroke="#2563EB"]').getAttribute('d'));
    const yEndN500 = parseEndY(await chartBox.locator('svg path[stroke="#D97706"]').getAttribute('d'));
    expect(yEndLucid).toBeGreaterThan(yEndN50);
    expect(yEndN50).toBeGreaterThan(yEndN500);

    // Switching to 3Y, 6M, and 3M changes valuations and returns cleanly each time
    await chartBox.locator('button:has-text("3Y")').click();
    await expect(chartBox.locator('[data-testid="growth-lucid-value"]')).toHaveText('₹1,93,630.00');
    await expect(chartBox.locator('[data-testid="growth-lucid-return"]')).toContainText('+93.63%');

    await chartBox.locator('button:has-text("6M")').click();
    await expect(chartBox.locator('[data-testid="growth-lucid-value"]')).toHaveText('₹1,09,159.83');
    await expect(chartBox.locator('[data-testid="growth-lucid-return"]')).toContainText('+9.16%');

    await chartBox.locator('button:has-text("3M")').click();
    await expect(chartBox.locator('[data-testid="growth-lucid-value"]')).toHaveText('₹1,02,640.00');
    await expect(chartBox.locator('[data-testid="growth-lucid-return"]')).toContainText('+2.64%');

    // Interactive benchmark metric '?' explanation buttons expand calculation & comparison formulas
    const sharpeHelpBtn = page.locator('[data-testid="metric-help-sharpe-ratio"]');
    await expect(sharpeHelpBtn).toBeVisible();
    await sharpeHelpBtn.click();
    const sharpePanel = page.locator('[data-testid="metric-help-panel-sharpe-ratio"]');
    await expect(sharpePanel).toBeVisible();
    await expect(sharpePanel).toContainText('Calculation:');
    await expect(sharpePanel).toContainText('Sharpe =');
  });

  test('Workflow 4: Start New Backtest handles transient failure with Retry recovery and never shows empty date placeholders', async ({ page }) => {
    await page.goto('/');
    await page.evaluate((jwt) => {
      localStorage.setItem('lucid_jwt', jwt);
    }, primaryToken);
    await page.reload();

    const viewBtn = page.locator('button:has-text("View My Portfolio"), button:has-text("My Portfolio")').first();
    await expect(viewBtn).toBeVisible({ timeout: 10000 });
    await viewBtn.click();
    await expect(page.locator('text=Your Money, in Perspective')).toBeVisible({ timeout: 15000 });

    await page.locator('nav button:has-text("Backtesting"), header button:has-text("Backtesting")').first().click();
    await expect(page.locator('[data-testid="backtesting-workspace"]')).toBeVisible({ timeout: 10000 });

    // Force initial /backtests/metadata calls to fail (exhausting auto-retries) so the Retry UX is exercised
    let blockMetadata = true;
    await page.route('**/api/v1/backtests/metadata', async (route) => {
      if (blockMetadata) {
        return route.abort('failed');
      }
      return route.continue();
    });

    await page.locator('button:has-text("Start New Backtest")').click();
    const wizard = page.locator('[data-testid="backtest-config-wizard"]');
    await expect(wizard).toBeVisible({ timeout: 10000 });
    await expect(wizard).not.toContainText('( to IST)');

    const retryBtn = wizard.locator('[data-testid="retry-backtest-config"]');
    await expect(retryBtn).toBeVisible({ timeout: 15000 });

    // Restore backend route and click Retry -> dates, portfolio dropdowns, and stock basket load cleanly
    blockMetadata = false;
    await retryBtn.click();
    await expect(retryBtn).toBeHidden({ timeout: 15000 });
    await expect(wizard).toContainText(/\d{4}-\d{2}-\d{2} to \d{4}-\d{2}-\d{2} IST/);
    await expect(wizard.locator('table tbody tr').first()).toBeVisible({ timeout: 10000 });
  });

  test('Workflow 5: Mode B Point-in-Time configuration, Style Benchmark curve, and Regime breakdown UI render cleanly', async ({ page }) => {
    await page.goto('/');
    await page.evaluate((jwt) => {
      localStorage.setItem('lucid_jwt', jwt);
    }, primaryToken);
    await page.reload();

    const viewBtn = page.locator('button:has-text("View My Portfolio"), button:has-text("My Portfolio")').first();
    await expect(viewBtn).toBeVisible({ timeout: 10000 });
    await viewBtn.click();
    await expect(page.locator('text=Your Money, in Perspective')).toBeVisible({ timeout: 15000 });

    await page.locator('nav button:has-text("Backtesting"), header button:has-text("Backtesting")').first().click();
    await expect(page.locator('[data-testid="backtesting-workspace"]')).toBeVisible({ timeout: 10000 });

    await page.route('**/api/v1/backtests/metadata**', async (route) => {
      const resp = await route.fetch();
      const body = await resp.json();
      body.modes.MODE_B_POINT_IN_TIME = {
        available: true,
        label: 'Mode B: Point-in-Time Lucid Strategy Backtest',
        description: 'Mode B Point-in-Time ready for NIFTY_50: 60 securities with 27 stamped XBRL quarters.',
      };
      await route.fulfill({ json: body });
    });

    await page.locator('button:has-text("Start New Backtest")').click();
    const wizard = page.locator('[data-testid="backtest-config-wizard"]');
    await expect(wizard).toBeVisible({ timeout: 10000 });

    const modeBBtn = wizard.locator('button:has-text("Mode B: Point-in-Time")');
    await expect(modeBBtn).toBeVisible();
    await modeBBtn.click();

    await expect(wizard.locator('[data-testid="pit-universe-select"]')).toBeVisible();
    await expect(wizard.locator('[data-testid="style-benchmark-select"]')).toBeVisible();
    await expect(wizard.locator('text=Mode B Ready')).toBeVisible();
    await expect(wizard.locator('button:has-text("Run Historical Backtest")')).toBeEnabled();

    // Render Mode B results dashboard with Style Benchmark + Historical Regime summary
    const mockBtId = '00000000-0000-4000-8000-000000000b05';
    await page.route(`**/api/v1/backtests/${mockBtId}/results`, async (route) => {
      await route.fulfill({
        json: {
          backtest_id: mockBtId,
          title: 'Mode B PIT Strategy (NIFTY_50)',
          status: 'completed',
          backtest_mode: 'MODE_B_POINT_IN_TIME',
          source_type: 'manual',
          requested_start_date: '2024-01-02',
          requested_end_date: '2024-04-02',
          effective_start_date: '2024-01-02',
          effective_end_date: '2024-04-02',
          initial_capital: 100000,
          config: {
            cash_reserve_pct: 2.5,
            allocation_method: 'lucid_recommended',
            rebalance_frequency: 'quarterly',
            dividend_handling: 'reinvest_pro_rata',
            include_transaction_costs: true,
            broker_profile_id: 'zerodha',
            slippage_bps: 5,
            pit_universe_code: 'NIFTY_50',
            style_benchmark_code: 'NIFTY_MIDCAP_150',
            regime_tilt_enabled: true,
            risk_free_rate_pct: 7.0,
          },
          input_composition: [],
          summary_metrics: {
            initial_value: 100000,
            final_value: 112500,
            total_pnl: 12500,
            total_return_pct: 12.5,
            cagr_pct: 48.2,
            annualized_volatility_pct: 14.1,
            max_drawdown_pct: 4.5,
            sharpe_ratio: 1.9,
            sortino_ratio: 2.4,
            calmar_ratio: 4.1,
            annualized_metrics_available: true,
            trading_days: 63,
            calendar_days: 91,
            excess_return_vs_nifty50_tri_pct: 4.5,
            excess_return_vs_nifty500_tri_pct: 2.5,
            regime_summary: { BULL: 42, MODERATE: 15, VOLATILE: 4, EXTREME: 2 },
          },
          benchmark_metrics: {
            nifty50_tri: { initial_value: 100000, final_value: 108000, total_pnl: 8000, total_return_pct: 8.0, cagr_pct: 30.1, annualized_volatility_pct: 12.0, max_drawdown_pct: 3.8, sharpe_ratio: 1.5, sortino_ratio: 1.9, calmar_ratio: 3.1, annualized_metrics_available: true, trading_days: 63, calendar_days: 91 },
            nifty500_tri: { initial_value: 100000, final_value: 110000, total_pnl: 10000, total_return_pct: 10.0, cagr_pct: 37.5, annualized_volatility_pct: 13.0, max_drawdown_pct: 4.2, sharpe_ratio: 1.6, sortino_ratio: 2.1, calmar_ratio: 3.4, annualized_metrics_available: true, trading_days: 63, calendar_days: 91 },
            style_benchmark: {
              initial_value: 100000, final_value: 111200, total_pnl: 11200, total_return_pct: 11.2, cagr_pct: 42.0,
              annualized_volatility_pct: 15.2, max_drawdown_pct: 5.1, sharpe_ratio: 1.7, sortino_ratio: 2.2, calmar_ratio: 3.2,
              annualized_metrics_available: true, trading_days: 63, calendar_days: 91,
              index_code: 'NIFTY_MIDCAP_150_PRI', label: 'Nifty Midcap 150 Price Index', is_price_only: true,
              excess_return_pct: 1.3, beta_style: 0.92, alpha_style_pct: 2.1,
            },
          },
          returns_breakdown: { monthly_grid: [{ year: 2024, months: { 1: 4.2, 2: 4.1, 3: 3.8 } }], annual_returns: [], sector_contributions: [] },
          transaction_summary: { total_purchase_value: 100000, total_sell_value: 0, number_of_trades: 10, dividend_events: 0, brokerage: 20, stt: 100, exchange_charges: 3, sebi_charges: 1, stamp_duty: 15, gst: 4, slippage_cost: 50, total_transaction_costs: 193, dividend_receipts: 0, cash_drag_avg_pct: 2.5, broker_profile_name: 'Zerodha', costs_included: true, slippage_bps: 5 },
          allocation_snapshots: { recommended: { TCS: 50, HDFCBANK: 50 }, initial_executed: { date: '2024-01-02', cash_pct: 2.5, weights: { TCS: 48.5, HDFCBANK: 49.0 } }, final: { date: '2024-04-02', cash_pct: 2.5, weights: { TCS: 49.0, HDFCBANK: 48.5 } }, avg_cash_pct: 2.5 },
          data_quality: { requested_start_date: '2024-01-02', requested_end_date: '2024-04-02', effective_start_date: '2024-01-02', effective_end_date: '2024-04-02', observations_evaluated: 3, warnings: [], has_warnings: false },
          disclosures: ['MODE B — POINT-IN-TIME ZERO-LOOK-AHEAD STRATEGY SIMULATION: Rebalances evaluated strictly as of each signal date.'],
          created_at: '2026-12-12T08:00:00Z',
        },
      });
    });
    await page.route(`**/api/v1/backtests/${mockBtId}/equity-curve`, async (route) => {
      await route.fulfill({
        json: {
          backtest_id: mockBtId,
          initial_capital: 100000,
          points: [
            { trade_date: '2024-01-02', portfolio_value: 100000, cash_balance: 2500, invested_equity_value: 97500, cumulative_dividends: 0, cumulative_costs: 100, nifty50_tri_value: 100000, nifty500_tri_value: 100000, portfolio_drawdown_pct: 0, nifty50_drawdown_pct: 0, nifty500_drawdown_pct: 0, style_benchmark_code: 'NIFTY_MIDCAP_150_PRI', style_benchmark_value: 100000, style_benchmark_drawdown_pct: 0, market_regime: 'BULL', india_vix: 13.5 },
            { trade_date: '2024-02-15', portfolio_value: 106000, cash_balance: 2500, invested_equity_value: 103500, cumulative_dividends: 0, cumulative_costs: 150, nifty50_tri_value: 104000, nifty500_tri_value: 105000, portfolio_drawdown_pct: 0, nifty50_drawdown_pct: 0, nifty500_drawdown_pct: 0, style_benchmark_code: 'NIFTY_MIDCAP_150_PRI', style_benchmark_value: 105500, style_benchmark_drawdown_pct: 0, market_regime: 'MODERATE', india_vix: 15.8 },
            { trade_date: '2024-04-02', portfolio_value: 112500, cash_balance: 2500, invested_equity_value: 110000, cumulative_dividends: 0, cumulative_costs: 193, nifty50_tri_value: 108000, nifty500_tri_value: 110000, portfolio_drawdown_pct: 0, nifty50_drawdown_pct: 0, nifty500_drawdown_pct: 0, style_benchmark_code: 'NIFTY_MIDCAP_150_PRI', style_benchmark_value: 111200, style_benchmark_drawdown_pct: 0, market_regime: 'BULL', india_vix: 12.9 },
          ],
        },
      });
    });
    for (const sub of ['trades', 'contributions', 'data-quality']) {
      await page.route(`**/api/v1/backtests/${mockBtId}/${sub}`, async (route) => {
        await route.fulfill({ json: { backtest_id: mockBtId, trades: [], contributions: [], coverage: [] } });
      });
    }
    await page.route('**/api/v1/backtests', async (route) => {
      if (route.request().method() === 'POST') {
        await route.fulfill({
          status: 201,
          json: {
            backtest_id: mockBtId,
            title: 'Mode B PIT Strategy (NIFTY_50)',
            status: 'completed',
            status_message: 'Backtest completed successfully.',
          },
        });
      } else {
        await route.continue();
      }
    });
    await page.route(`**/api/v1/backtests/${mockBtId}`, async (route) => {
      await route.fulfill({
        json: {
          backtest_id: mockBtId,
          status: 'completed',
          status_message: 'Backtest completed successfully.',
        },
      });
    });

    await wizard.locator('button:has-text("Run Historical Backtest")').click();

    const dash = page.locator('[data-testid="backtest-results-dashboard"]');
    await expect(dash).toBeVisible({ timeout: 15000 });
    await expect(dash).toContainText('Mode B: Point-in-Time Strategy');
    await expect(dash).toContainText('Nifty Midcap 150 Price Index');
    await expect(dash.locator('[data-testid="growth-strip-style"]')).toBeVisible();
    await expect(dash).toContainText('Historical Regime Replay Breakdown');
  });
});
