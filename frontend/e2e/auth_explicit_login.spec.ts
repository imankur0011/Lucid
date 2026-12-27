/**
 * Playwright E2E spec verifying explicit authentication without automatic demo login.
 * Confirms fresh visits stay logged out, manual auth CTAs work, and invalid JWTs are cleared.
 */
import { test, expect } from '@playwright/test';

test.describe('Explicit Authentication & No Auto-Login Flow', () => {
  test('Fresh visit stays logged out; Navbar/Landing auth flows open AuthView and manual demo works', async ({ page }) => {
    await page.goto('/');

    // Allow mount effect to settle, then confirm no automatic demo JWT was created
    await page.waitForTimeout(500);
    const initialToken = await page.evaluate(() => localStorage.getItem('lucid_jwt'));
    expect(initialToken).toBeNull();

    // Navbar should show "Log In" instead of authenticated "Profile Account"
    const navLoginBtn = page.locator('header button:has-text("Log In")');
    await expect(navLoginBtn).toBeVisible();
    await expect(page.locator('button[aria-label="Profile Account"]')).toHaveCount(0);

    // Landing page should have clean, non-redundant auth CTAs (single Create Account, single Log In, single Demo)
    await expect(page.locator('button:has-text("Create Account"), button:has-text("Get Started"), button:has-text("Start Your Onboarding")')).toHaveCount(1);
    await expect(page.locator('button:has-text("Create Account")')).toBeVisible();
    await expect(page.locator('button:has-text("Try as Demo Investor")')).toBeVisible();
    await expect(page.locator('button:has-text("Log In")')).toHaveCount(1);
    await expect(page.locator('text=Active Portfolio Ready')).toHaveCount(0);

    // Clicking Navbar "Log In" opens AuthView on Login tab ("Welcome Back")
    await navLoginBtn.click();
    await expect(page.locator('h1:has-text("Welcome Back")')).toBeVisible();
    await expect(page.locator('button:has-text("Log In to Lucid")')).toBeVisible();

    // Return to Landing and click "Create Account" -> opens Registration tab
    await page.click('button:has-text("← Back to Overview")');
    await page.click('button:has-text("Create Account")');
    await expect(page.locator('h1:has-text("Create Your Investor Profile")')).toBeVisible();
    await expect(page.locator('button:has-text("Create Profile & Continue")')).toBeVisible();

    // Return to Landing and trigger manual "Try as Demo Investor"
    await page.click('button:has-text("← Back to Overview")');
    await page.click('button:has-text("Try as Demo Investor")');
    await expect(page.locator('text=Step 1 of 6: About You')).toBeVisible({ timeout: 10000 });

    const demoToken = await page.evaluate(() => localStorage.getItem('lucid_jwt'));
    expect(demoToken).toBeTruthy();
  });

  test('Invalid stored JWT token is rejected and cleared on reload', async ({ page }) => {
    await page.goto('/');
    await page.evaluate(() => {
      localStorage.setItem('lucid_jwt', 'invalid.tampered.jwt.token');
    });
    await page.reload();

    // Wait for /auth/me verification to reject and clear the invalid token
    await expect(page.locator('header button:has-text("Log In")')).toBeVisible({ timeout: 10000 });
    await page.waitForFunction(() => localStorage.getItem('lucid_jwt') === null, { timeout: 10000 });
    const clearedToken = await page.evaluate(() => localStorage.getItem('lucid_jwt'));
    expect(clearedToken).toBeNull();
  });
});
