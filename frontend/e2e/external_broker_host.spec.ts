/**
 * Playwright E2E spec validating cross-origin portfolio handoff to the external Broker Backtest Host.
 * Spawns an isolated broker server bound to portfolio_e2e_isolated and verifies end-to-end rendering.
 */
import { expect, test } from '@playwright/test';
import { spawn, type ChildProcess } from 'child_process';
import fs from 'fs';
import http from 'http';
import path from 'path';

const APP_ROOT = path.resolve(__dirname, '..', '..');
const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000/api/v1';
const BROKER_PORT = 4105;
const BROKER_URL = `http://127.0.0.1:${BROKER_PORT}`;

/** Parses key-value pairs from a local .env file while stripping surrounding quotes and comments. */
function readDotenv(dotenvPath: string): Record<string, string> {
  const out: Record<string, string> = {};
  if (!fs.existsSync(dotenvPath)) return out;
  for (const raw of fs.readFileSync(dotenvPath, 'utf-8').split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith('#') || !line.includes('=')) continue;
    const eq = line.indexOf('=');
    const k = line.slice(0, eq).trim();
    let v = line.slice(eq + 1).trim();
    if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) {
      v = v.slice(1, -1);
    }
    out[k] = v;
  }
  return out;
}

/** Polls the external broker host health endpoint until HTTP 200 or throws after timeoutMs. */
async function waitForBrokerHealth(url: string, timeoutMs = 25000): Promise<void> {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const ok = await new Promise<boolean>((resolve) => {
      const req = http.get(url, (res) => resolve(res.statusCode === 200));
      req.on('error', () => resolve(false));
    });
    if (ok) return;
    await new Promise((r) => setTimeout(r, 400));
  }
  throw new Error(`Timed out waiting for external broker test host at ${url}`);
}

test.describe.serial('External Broker Backtesting Host (Separate Origin) Workflow', () => {
  test.setTimeout(120000);
  let brokerProc: ChildProcess | null = null;

  test.beforeAll(async () => {
    const dotenv = readDotenv(path.join(APP_ROOT, '.env'));
    const pgHost = process.env.POSTGRES_HOST || dotenv.POSTGRES_HOST || '127.0.0.1';
    const pgPort = process.env.POSTGRES_PORT || dotenv.POSTGRES_PORT || '5432';
    const pgUser = process.env.POSTGRES_USER || dotenv.POSTGRES_USER || 'postgres';
    const pgPass = process.env.POSTGRES_PASSWORD ?? dotenv.POSTGRES_PASSWORD ?? '';
    const auth = pgPass ? `${pgUser}:${pgPass}@` : `${pgUser}@`;
    const e2eDbUrl = `postgresql+psycopg2://${auth}${pgHost}:${pgPort}/portfolio_e2e_isolated`;

    const posixPy = path.join(APP_ROOT, '.venv', 'bin', 'python');
    const pyBin = fs.existsSync(posixPy) ? posixPy : 'python3';

    brokerProc = spawn(
      pyBin,
      ['-m', 'uvicorn', 'broker_app.main:app', '--host', '127.0.0.1', '--port', String(BROKER_PORT)],
      {
        cwd: APP_ROOT,
        env: {
          ...process.env,
          PYTHONPATH: APP_ROOT,
          APP_ENV: 'development',
          POSTGRES_HOST: pgHost,
          POSTGRES_PORT: pgPort,
          POSTGRES_USER: pgUser,
          POSTGRES_PASSWORD: pgPass,
          POSTGRES_DB: 'portfolio_e2e_isolated',
          DATABASE_URL: e2eDbUrl,
          BROKER_HOST: '127.0.0.1',
          BROKER_PORT: String(BROKER_PORT),
        },
        stdio: 'ignore',
      }
    );

    await waitForBrokerHealth(`${BROKER_URL}/api/broker/health`);
  });

  test.afterAll(() => {
    if (brokerProc && !brokerProc.killed) {
      brokerProc.kill('SIGTERM');
    }
  });

  test('Lucid exports portfolio basket via Broker Host handoff and renders backtest on separate host UI', async ({ page, context }) => {
    const uniqueEmail = `ext_broker_${Date.now()}@lucid.local`;
    const regRes = await page.request.post(`${API_BASE}/auth/register`, {
      data: {
        email: uniqueEmail,
        password: 'LucidBrokerE2E!2026',
        full_name: 'Broker Handoff Investor',
        experience_level: 'intermediate',
      },
    });
    expect(regRes.ok()).toBeTruthy();
    const { access_token: token } = await regRes.json();

    await page.goto('/');
    await page.evaluate((jwt) => localStorage.setItem('lucid_jwt', jwt), token);
    await page.reload();

    const startBtn = page.locator('button:has-text("Get Started"), button:has-text("Build a Portfolio")').first();
    await expect(startBtn).toBeVisible({ timeout: 10000 });
    await startBtn.click();

    for (let i = 1; i <= 5; i++) {
      await expect(page.locator(`text=Step ${i} of 6`)).toBeVisible({ timeout: 15000 });
      await page.click('button:has-text("Continue →"), button:has-text("Continue")');
    }
    await expect(page.locator('text=Step 6 of 6')).toBeVisible({ timeout: 15000 });
    await page.click('button:has-text("Generate My Portfolio")');
    await expect(page.locator('text=Your Money, in Perspective')).toBeVisible({ timeout: 45000 });

    // Spy on window.open to verify exact cross-host handoff URL without relying on an external port 4000 listener
    await page.evaluate(() => {
      (window as unknown as { __capturedBrokerUrl?: string }).__capturedBrokerUrl = undefined;
      window.open = ((url?: string | URL) => {
        (window as unknown as { __capturedBrokerUrl?: string }).__capturedBrokerUrl = String(url || '');
        return null;
      }) as typeof window.open;
    });

    const brokerBtn = page.locator('[data-testid="open-external-broker-btn"]');
    await expect(brokerBtn).toBeVisible();
    await brokerBtn.click();

    const targetUrl = await page.evaluate(
      () => (window as unknown as { __capturedBrokerUrl?: string }).__capturedBrokerUrl || ''
    );

    expect(targetUrl).toContain('#lucid_import=');
    const fragment = targetUrl.slice(targetUrl.indexOf('#'));

    // Open the external Broker Host UI directly with the handoff fragment on separate host/port
    const brokerPage = await context.newPage();
    await brokerPage.goto(`${BROKER_URL}/${fragment}`);

    await expect(brokerPage.locator('#handoffBanner')).toBeVisible({ timeout: 10000 });
    await expect(brokerPage.locator('#handoffTitle')).toContainText('Imported Portfolio from Lucid');
    await expect(brokerPage.locator('#holdingsCount')).not.toHaveText('0');

    // Auto-run executes historical backtest directly on the broker host and renders full results UI
    await expect(brokerPage.locator('#resultsDashboard')).toBeVisible({ timeout: 45000 });
    await expect(brokerPage.locator('#kpiGrid')).toContainText('Imported Basket Final Value');
    await expect(brokerPage.locator('#kpiGrid')).toContainText('Nifty 50 TRI Benchmark');
    await expect(brokerPage.locator('#kpiGrid')).toContainText('Nifty 500 TRI Benchmark');
    await expect(brokerPage.locator('#growthChartBox svg path').first()).toBeVisible();
    await expect(brokerPage.locator('#drawdownChartBox svg path').first()).toBeVisible();
    await expect(brokerPage.locator('#costTableBody')).toContainText('STT (Delivery)');
    await brokerPage.close();
  });

  test('External Broker Web UI imports pasted Lucid Order Slip and runs backtest independently', async ({ page }) => {
    await page.goto(BROKER_URL);
    await expect(page.locator('text=ApexBroker Backtest Terminal')).toBeVisible();

    await page.click('button[data-import-tab="paste"]');
    await page.fill(
      '#pasteTextarea',
      'RELIANCE | BUY 20 sh @ ₹2500.00 = ₹50,000 (50.0%) [Energy]\nTCS | BUY 13 sh @ ₹3800.00 = ₹49,400 (50.0%) [IT]'
    );
    await page.click('#parsePasteBtn');

    await expect(page.locator('#holdingsCount')).toHaveText('2', { timeout: 10000 });
    await page.click('#runBacktestBtn');

    await expect(page.locator('#resultsDashboard')).toBeVisible({ timeout: 45000 });
    await expect(page.locator('#kpiGrid')).not.toContainText('Unavailable');
    await expect(page.locator('#benchmarkTableBody')).toContainText('Total Return');
    await expect(page.locator('#benchmarkTableBody')).toContainText('Sharpe Ratio');
    await expect(page.locator('#calendarReturnsStrip')).not.toContainText('Unavailable');
    await expect(page.locator('#contribTableBody')).toContainText('RELIANCE');
    await expect(page.locator('#contribTableBody')).toContainText('TCS');
  });

  test('External Broker Web UI extracts full metadata from Standard Order CSV & Zerodha Kite CSV and runs backtest', async ({ page }) => {
    await page.goto(BROKER_URL);
    await page.click('button[data-import-tab="paste"]');

    const standardCsv = [
      'Symbol,Security Name,Sector,Exchange,Action,Shares Quantity,Limit Price (INR),Order Amount (INR),Target Weight (%)',
      'RELIANCE,Reliance Industries Ltd.,Energy,NSE,BUY,20,2500.00,50000.00,50.00%',
      'TCS,Tata Consultancy Services Ltd.,IT,NSE,BUY,12,4000.00,48000.00,50.00%',
      '',
      'Cash Reserve (INR),2000.00',
      'Total Investment Capital (INR),100000.00',
    ].join('\n');

    await page.fill('#pasteTextarea', standardCsv);
    await page.click('#parsePasteBtn');

    await expect(page.locator('#importSummaryBox')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('#extractionNudge')).toBeVisible();
    await expect(page.locator('#extractionNudgeTitle')).toContainText('Extracted Successfully');
    await expect(page.locator('#importFormatBadge')).toContainText('Lucid Standard Order CSV');
    await expect(page.locator('#importStatsGrid')).toContainText('32 sh');
    await expect(page.locator('#importStatsGrid')).toContainText('2,000.00');
    await expect(page.locator('#holdingsTbody')).toContainText('20 sh');
    await expect(page.locator('#holdingsTbody')).toContainText('12 sh');
    await expect(page.locator('#capitalInput')).toHaveValue('100000');

    // Toggle to Actual Order % (+Cash) and back
    await page.click('#useOrderWeightsBtn');
    await expect(page.locator('#cashReserveInput')).toHaveValue('2.00');
    await page.click('#useTargetWeightsBtn');
    await expect(page.locator('#cashReserveInput')).toHaveValue('0.00');

    // Also test Zerodha Kite CSV derives capital from Qty * Price & triggers extraction nudge
    const zerodhaCsv = [
      'Instrument,Exchange,Action,Order Type,Quantity,Price,Product',
      'RELIANCE,NSE,BUY,LIMIT,30,2000.00,CNC',
      'INFY,NSE,BUY,LIMIT,20,1000.00,CNC',
    ].join('\n');
    await page.fill('#pasteTextarea', zerodhaCsv);
    await page.click('#parsePasteBtn');

    await expect(page.locator('#extractionNudge')).toBeVisible();
    await expect(page.locator('#extractionNudgeMeta')).toContainText('50 shares');
    await expect(page.locator('#importFormatBadge')).toContainText('Zerodha Kite Basket CSV');
    await expect(page.locator('#capitalInput')).toHaveValue('80000');
    await expect(page.locator('#holdingsTbody')).toContainText('30 sh');
    await expect(page.locator('#holdingsTbody')).toContainText('20 sh');

    // Run full historical backtest from the top Extraction Nudge button
    await page.click('#nudgeRunBacktestBtn');
    await expect(page.locator('#resultsDashboard')).toBeVisible({ timeout: 45000 });
    await expect(page.locator('#topRerunBtn')).toBeVisible();
    await expect(page.locator('#newBacktestBtn')).toBeVisible();
    await expect(page.locator('#kpiGrid')).not.toContainText('Gross: Unavailable');
    await expect(page.locator('#benchmarkTableBody')).toContainText('Total Return');
    await expect(page.locator('#benchmarkTableBody')).toContainText('CAGR (Annualized)');
    await expect(page.locator('#benchmarkTableBody')).toContainText('Information Ratio');
    await expect(page.locator('#calendarReturnsStrip')).not.toContainText('CY 0');
    await expect(page.locator('#calendarReturnsStrip')).not.toContainText('Unavailable');

    // Clicking New Backtest resets dashboard cleanly so another CSV / backtest can be run
    await page.click('#newBacktestBtn');
    await expect(page.locator('#resultsDashboard')).toBeHidden();
    await expect(page.locator('#emptyStateCard')).toBeVisible();
    await expect(page.locator('#emptyRunExtractedBtn')).toBeVisible();

    // Uploading a CSV file directly works and surfaces filename in Extraction Nudge
    await page.click('button[data-import-tab="upload"]');
    await page.setInputFiles('#fileInput', {
      name: 'lucid_orders_v134.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(standardCsv, 'utf-8'),
    });
    await expect(page.locator('#extractionNudge')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('#extractionNudgeTitle')).toContainText('lucid_orders_v134.csv');
    await expect(page.locator('#emptyRunExtractedBtn')).toBeVisible();
  });
});
