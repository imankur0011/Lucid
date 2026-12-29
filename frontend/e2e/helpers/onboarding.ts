/**
 * Shared Playwright helper for stepping through Lucid's 6-stage guided onboarding wizard.
 * Selects Step 4 mandatory risk options via stable data-option-code attributes across all experience tiers.
 */
import { expect, type Page } from '@playwright/test';

export interface OnboardingOptions {
  objectiveCode?: string;
  downturnCode?: string;
  emergencyCode?: string;
}

/** Answers the 3 mandatory non-duplicate risk questions on Step 4 (or the offline fallback selector). */
export async function answerMandatoryRiskQuestions(
  page: Page,
  opts: OnboardingOptions = {}
): Promise<void> {
  const objective = opts.objectiveCode ?? 'OBJ_BALANCED_GROWTH';
  const downturn = opts.downturnCode ?? 'REACT_HOLD';
  const emergency = opts.emergencyCode ?? 'EMERGENCY_FULL';

  const firstOption = page.locator(`button[data-option-code="${objective}"]`).first();
  const hasLoadedQuestions = await firstOption.isVisible({ timeout: 5000 }).catch(() => false);

  if (hasLoadedQuestions) {
    for (const code of [objective, downturn, emergency]) {
      const btn = page.locator(`button[data-option-code="${code}"]`).first();
      await expect(btn).toBeVisible({ timeout: 5000 });
      await btn.click();
    }
    return;
  }

  const fallback = page.locator('button:has-text("Moderate (Recommended)")').first();
  if (await fallback.isVisible({ timeout: 2000 }).catch(() => false)) {
    await fallback.click();
  }
}

/** Steps cleanly through Stages 1–6 of the guided wizard and submits Generate My Portfolio. */
export async function completeGuidedOnboardingAndGenerate(
  page: Page,
  opts: OnboardingOptions = {}
): Promise<void> {
  for (let i = 1; i <= 5; i++) {
    await expect(page.locator(`text=Step ${i} of 6`)).toBeVisible({ timeout: 15000 });
    if (i === 4) {
      await answerMandatoryRiskQuestions(page, opts);
    }
    await page.click('button:has-text("Continue →")');
  }
  await expect(page.locator('text=Step 6 of 6')).toBeVisible({ timeout: 15000 });
  await page.click('button:has-text("Generate My Portfolio")');
}
