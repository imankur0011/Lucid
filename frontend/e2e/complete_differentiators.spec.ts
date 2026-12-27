/**
 * Playwright E2E spec covering differentiating features including alternatives, freshness badges,
 * changelog narration, corporate risk radar, crisis replay, CAS PDF upload UI, and benchmark charts.
 */
import { test, expect, type Page } from "@playwright/test";

/** Navigates to the dashboard using an existing portfolio or completes demo onboarding to generate one. */
async function enterDashboardWithPortfolio(page: Page) {
  await page.goto("/");
  if (
    await page
      .locator("text=Your Money, in Perspective")
      .isVisible({ timeout: 4000 })
      .catch(() => false)
  ) {
    return;
  }

  const viewBtn = page
    .locator(
      'button:has-text("View My Portfolio"), button:has-text("My Portfolio")',
    )
    .first();
  if (await viewBtn.isVisible({ timeout: 3000 }).catch(() => false)) {
    await viewBtn.click();
    await expect(page.locator("text=Your Money, in Perspective")).toBeVisible({
      timeout: 15000,
    });
    return;
  }

  const demoBtn = page
    .locator(
      'button:has-text("Try as Demo Investor"), button:has-text("Continue as Demo")',
    )
    .first();
  await demoBtn.click();

  for (let i = 1; i <= 5; i++) {
    await expect(page.locator(`text=Step ${i} of 6`)).toBeVisible({
      timeout: 15000,
    });
    await page.click(
      'button:has-text("Continue →"), button:has-text("Continue")',
    );
  }
  await expect(page.locator("text=Step 6 of 6")).toBeVisible({
    timeout: 15000,
  });
  await page.click('button:has-text("Generate My Portfolio")');
  await expect(page.locator("text=Your Money, in Perspective")).toBeVisible({
    timeout: 60000,
  });
}

test.describe("Complete Differentiating & Core Features E2E Suite", () => {
  test.setTimeout(150000);

  test("FR-D03 Alternatives, FR-D05 Freshness, FR-D07 Changelog, FR-D08 Risk Radar, FR-D02 Crisis Replay, FR-C10 CAS PDF UI, and Benchmarks Chart", async ({
    page,
  }) => {
    await enterDashboardWithPortfolio(page);

    // FR-D05: Data Freshness & Market Alignment Badges visible
    await expect(
      page
        .locator(
          "text=/Optimal Alignment|Mild Drift Detected|Rebalancing Recommended/i",
        )
        .first(),
    ).toBeVisible({
      timeout: 15000,
    });
    await expect(
      page
        .locator("text=/DB Verified|Research Quote|Delayed|Reference Model/i")
        .first(),
    ).toBeVisible({ timeout: 10000 });

    // FR-D03: Generate Alternative Scenarios inside Intelligence Suite
    const genAltBtn = page.locator(
      'button:has-text("Generate Defensive / Balanced / Growth")',
    );
    await expect(genAltBtn).toBeVisible({ timeout: 10000 });
    await genAltBtn.click();
    await expect(
      page.getByText("Defensive Capital Shield", { exact: true }),
    ).toBeVisible({ timeout: 25000 });
    await expect(
      page.getByText("Balanced Core Equilibrium", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("High-Conviction Growth", { exact: true }),
    ).toBeVisible();
    await expect(page.getByText(/What This Recommendation Means/i)).toHaveCount(
      3,
    );
    await expect(
      page.getByText(/Parameters & Weights Used/i).first(),
    ).toBeVisible();

    // FR-D03 Dynamic Refresh: Refresh Alternatives swaps to non-identical strategies & stock cohorts
    const refreshAltBtn = page.locator(
      '[data-testid="refresh-alternatives-btn"]',
    );
    await expect(refreshAltBtn).toBeVisible({ timeout: 10000 });
    await refreshAltBtn.click();
    await expect(
      page.getByText("Defensive Capital Shield", { exact: true }),
    ).toHaveCount(0, { timeout: 25000 });
    await expect(page.getByText(/What This Recommendation Means/i)).toHaveCount(
      3,
    );

    // FR-D03 Suggest More (+3): Appends 3 more distinct recommendations (3 -> 6 visible cards)
    const suggestMoreBtn = page.locator(
      '[data-testid="suggest-more-alternatives-btn"]',
    );
    await expect(suggestMoreBtn).toBeVisible({ timeout: 10000 });
    await suggestMoreBtn.click();
    await expect(page.getByText(/What This Recommendation Means/i)).toHaveCount(
      6,
      { timeout: 25000 },
    );

    // FR-D07: Narrated Change Log Tab
    await page.click('button:has-text("Narrated Change Log")');
    await expect(
      page.locator("text=/Initial Construction|Transition v/i").first(),
    ).toBeVisible({ timeout: 10000 });

    // FR-D08: Corporate News & Governance Risk Radar Tab
    await page.click('button:has-text("News & Governance Radar")');
    const liveScanBtn = page.locator('[data-testid="run-live-risk-scan-btn"]');
    await expect(liveScanBtn).toBeVisible({ timeout: 10000 });
    await liveScanBtn.click();
    await expect(
      page.locator(
        "text=/LIVE RSS CONNECTED|RSS OFFLINE|DB DISCLOSURE CACHE/i",
      ),
    ).toBeVisible({ timeout: 25000 });

    // FR-D02: Stress Scenarios Tab -> Historical Crisis Replay
    await page.click('button:has-text("Stress Tests & AI")');
    await expect(
      page.locator("text=Historical Indian Market Crisis Replay"),
    ).toBeVisible({ timeout: 15000 });
    await expect(
      page.locator("text=2020 COVID-19 Pandemic Shock"),
    ).toBeVisible();
    await expect(
      page.locator("text=2008 Global Financial Crisis"),
    ).toBeVisible();

    // FR-C10: Diagnosis Tab -> Demat CAS PDF / CSV Upload Input
    await page.click('button:has-text("Demat Diagnosis")');
    await expect(
      page.locator('button:has-text("Upload CAS PDF / CSV")'),
    ).toBeVisible({ timeout: 10000 });
    await page.click('button:has-text("Upload CAS PDF / CSV")');
    await expect(
      page.locator("text=Supports CDSL e-CAS, NSDL CAS (.pdf)"),
    ).toBeVisible();

    // Backtesting Tab -> Overview, SLSQP Baseline Evaluation & Growth Trajectory SVG
    await page.click('button:has-text("Backtesting")');
    await expect(
      page.locator('[data-testid="backtesting-workspace"]'),
    ).toBeVisible({ timeout: 10000 });
    await page.click('button:has-text("SLSQP Optimizer Baseline")');
    await expect(
      page.locator("text=Backtesting & Benchmark Comparative Evaluation"),
    ).toBeVisible({ timeout: 10000 });
    await expect(
      page.locator("text=Cumulative Portfolio Growth Trajectory"),
    ).toBeVisible({ timeout: 15000 });
    const eqCard = page.locator('[data-testid="benchmark-card-equal_weight"]');
    const mktCard = page.locator('[data-testid="benchmark-card-market_index"]');
    await expect(eqCard).toBeVisible();
    await expect(mktCard).toBeVisible();
    const eqText = await eqCard.innerText();
    const mktText = await mktCard.innerText();
    expect(mktText).toContain("RELIANCE 30.0%");
    expect(mktText).not.toEqual(eqText);
  });
});
