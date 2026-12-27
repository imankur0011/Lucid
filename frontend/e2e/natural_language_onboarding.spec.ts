/**
 * Playwright E2E spec testing the natural-language investor onboarding flow and draft confirmations.
 * Covers extraction states, ambiguity handling, manual corrections, and handoff to the guided wizard.
 */
import { test, expect, type Page } from "@playwright/test";

/** Signs in via demo if needed and navigates to the onboarding mode chooser screen. */
async function ensureOnboardingChooser(page: Page) {
  test.setTimeout(60000);
  await page.goto("/");

  if (
    await page
      .locator("text=Let's understand your investment goals")
      .isVisible({ timeout: 2000 })
      .catch(() => false)
  ) {
    return;
  }

  const newPortBtn = page.locator('button:has-text("+ New Portfolio")').first();
  if (await newPortBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await newPortBtn.click();
    if (
      await page
        .locator("text=Let's understand your investment goals")
        .isVisible({ timeout: 4000 })
        .catch(() => false)
    ) {
      return;
    }
  }

  const demoBtn = page
    .locator('button:has-text("Try as Demo Investor")')
    .first();
  if (await demoBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
    await demoBtn.click();
  } else {
    const startBtn = page
      .locator(
        'button:has-text("Build a Portfolio"), button:has-text("Get Started"), button:has-text("Log In")',
      )
      .first();
    if (await startBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
      await startBtn.click();
      const authDemo = page
        .locator('button:has-text("Continue as Demo")')
        .first();
      if (await authDemo.isVisible({ timeout: 4000 }).catch(() => false)) {
        await authDemo.click();
      }
    }
  }

  // If landed on dashboard after demo login, click "+ New Portfolio"
  if (
    !(await page
      .locator("text=Let's understand your investment goals")
      .isVisible({ timeout: 2500 })
      .catch(() => false))
  ) {
    const npBtn = page.locator('button:has-text("+ New Portfolio")').first();
    if (await npBtn.isVisible({ timeout: 3000 }).catch(() => false)) {
      await npBtn.click();
    }
  }

  await expect(
    page.locator("text=Let's understand your investment goals"),
  ).toBeVisible({ timeout: 15000 });
}

test.describe("Natural-Language Investor Onboarding & Extraction E2E", () => {
  test("Module: Option B & C - Natural-Language AI Setup, Intelligent Extraction, and Guided Wizard Prefill", async ({
    page,
  }) => {
    await ensureOnboardingChooser(page);

    await expect(
      page.locator("text=Let's understand your investment goals"),
    ).toBeVisible();
    await expect(
      page.locator(
        "text=Choose how you would like to share your investment requirements.",
      ),
    ).toBeVisible();

    const nlpOptionBtn = page
      .locator('button:has-text("Describe your goals to Lucid")')
      .first();
    await expect(nlpOptionBtn).toBeVisible();
    await nlpOptionBtn.click();

    await expect(
      page.locator("text=Tell Lucid what you're looking to achieve"),
    ).toBeVisible();
    await expect(
      page.locator("text=Structured Investor Information Extraction"),
    ).toBeVisible();
    await expect(
      page.locator("text=SEBI RIA Compliant Extraction"),
    ).not.toBeVisible();

    const samplePromptBtn = page
      .locator(
        'button:has-text("Tech Professional"), button:has-text("Aggressive Compounding")',
      )
      .first();
    await expect(samplePromptBtn).toBeVisible();
    await samplePromptBtn.click();

    const textarea = page.locator("textarea");
    await expect(textarea).not.toHaveValue("");

    const analyzeBtn = page
      .locator('button:has-text("Analyze My Requirements")')
      .first();
    await expect(analyzeBtn).toBeVisible();
    await analyzeBtn.click();

    await expect(
      page.locator("text=Profile Successfully Extracted"),
    ).toBeVisible({ timeout: 20000 });
    await expect(page.locator("text=/Confidence:\\s*\\d+%/")).not.toBeVisible();
    await expect(
      page.locator('div.p-3:has(span:has-text("Investment Capital"))'),
    ).toContainText("3,50,000");
    await expect(
      page.locator('div.p-3:has(span:has-text("Time Horizon"))'),
    ).toContainText("60 Months");
    await expect(
      page.locator('div.p-3:has(span:has-text("Assessed Risk Tier"))'),
    ).toContainText(/moderate/i);

    const reviewBtn = page
      .locator('button:has-text("Review & Edit in Questionnaire")')
      .first();
    await expect(reviewBtn).toBeVisible();
    await reviewBtn.click();

    await expect(page.locator("text=Step 1 of 6: About You")).toBeVisible({
      timeout: 10000,
    });
    await page.click('button:has-text("Continue →")');
    await expect(
      page.locator("text=Step 2 of 6: Your Financial Goal"),
    ).toBeVisible();
    await page.click('button:has-text("Continue →")');
    await expect(
      page.locator("text=Step 3 of 6: Capital & Horizon"),
    ).toBeVisible();
    await expect(
      page
        .locator('button:has-text("₹3,50,000"), input[value="350000"]')
        .first(),
    ).toBeVisible();
  });

  test("Module: Verifies Ankur custom prompt sector mapping, experience level, and UI cleanliness", async ({
    page,
  }) => {
    await ensureOnboardingChooser(page);

    const nlpOptionBtn = page
      .locator('button:has-text("Describe your goals to Lucid")')
      .first();
    await expect(nlpOptionBtn).toBeVisible({ timeout: 10000 });
    await nlpOptionBtn.click();

    const ankurPrompt =
      "Hey I am Ankur, i am a 26 year old with 50,000 to invest for 2 years. I have a moderate risk appetite and a full 1-month emergency fund in bank FDs. I have no experience in mutual funds and want strong exposure to Information Technology and Banking, but please avoid Tobacco, and Betting.";
    await page.fill("textarea", ankurPrompt);

    const analyzeBtn = page
      .locator('button:has-text("Analyze My Requirements")')
      .first();
    await analyzeBtn.click();

    await expect(
      page.locator("text=Profile Successfully Extracted"),
    ).toBeVisible({ timeout: 20000 });
    await expect(
      page.locator("text=dynamic_heuristic_nlp_extractor"),
    ).not.toBeVisible();

    await expect(
      page.locator('div.p-3:has(span:has-text("Investment Capital"))'),
    ).toContainText("50,000");
    await expect(
      page.locator('div.p-3:has(span:has-text("Time Horizon"))'),
    ).toContainText("24 Months (2 Yrs)");
    await expect(
      page.locator('div.p-3:has(span:has-text("Experience & Knowledge"))'),
    ).toContainText(/beginner/i);
    await expect(
      page.locator('div.p-3:has(span:has-text("Emergency Reserve"))'),
    ).toContainText(/1 Month|Partial/i);

    const prefBlock = page
      .locator('div.p-3:has(span:has-text("Preferred Sectors"))')
      .last();
    await expect(prefBlock).toContainText("Information Technology");
    await expect(prefBlock).toContainText("Financial Services");

    const exclBlock = page
      .locator('div.p-3:has(span:has-text("Excluded Sectors"))')
      .last();
    await expect(exclBlock).toContainText("Tobacco");
    await expect(exclBlock).toContainText(/Betting/i);
    await expect(exclBlock).not.toContainText("Information Technology");
  });

  test("Module: Eliminates stale sectors when prompt edits remove IT/Banking/Tobacco", async ({
    page,
  }) => {
    await ensureOnboardingChooser(page);
    await page
      .locator('button:has-text("Describe your goals to Lucid")')
      .first()
      .click();

    const promptWithSectors =
      "I am a 29-year-old software architect with ₹3,50,000 to invest for 5 years for long-term wealth creation. I have a moderate risk appetite and a full 9-month emergency fund in bank FDs. I have intermediate experience in mutual funds and want strong exposure to Information Technology and Banking, but please avoid Tobacco.";
    await page.fill("textarea", promptWithSectors);
    await page
      .locator('button:has-text("Analyze My Requirements")')
      .first()
      .click();

    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).toBeVisible({ timeout: 20000 });
    await expect(
      page.locator('div.p-3:has(span:has-text("Preferred Sectors"))').last(),
    ).toContainText("Information Technology");
    await expect(
      page.locator('div.p-3:has(span:has-text("Excluded Sectors"))').last(),
    ).toContainText("Tobacco");

    // Now replace textarea with screenshot 4 prompt (no sector preferences, occupation + bank FDs only)
    const promptWithoutSectors =
      "I am a 29-year-old software architect with ₹3,50,000 to invest for 5 years. I have a moderate risk appetite and a full 9-month emergency fund in bank FDs..";
    await page.fill("textarea", promptWithoutSectors);

    // Editing text MUST immediately mark previous extraction stale and hide active review card!
    await expect(
      page.locator('[data-testid="stale-extraction-banner"]'),
    ).toBeVisible();
    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).not.toBeVisible();

    await page
      .locator('button:has-text("Analyze My Requirements")')
      .first()
      .click();
    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).toBeVisible({ timeout: 20000 });

    const prefBlock = page
      .locator('div.p-3:has(span:has-text("Preferred Sectors"))')
      .last();
    await expect(prefBlock).toContainText("Preferred Sectors (0)");
    await expect(prefBlock).not.toContainText("Information Technology");
    await expect(prefBlock).not.toContainText("Financial Services");

    const exclBlock = page
      .locator('div.p-3:has(span:has-text("Excluded Sectors"))')
      .last();
    await expect(exclBlock).toContainText("Excluded Sectors (0)");
    await expect(exclBlock).not.toContainText("Tobacco");
  });

  test("Module: Minimal input blocks generation and continuation clarification completes draft", async ({
    page,
  }) => {
    await ensureOnboardingChooser(page);
    await page
      .locator('button:has-text("Describe your goals to Lucid")')
      .first()
      .click();

    await page.fill("textarea", "My name is Rahul.");
    await page
      .locator('button:has-text("Analyze My Requirements")')
      .first()
      .click();

    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).toBeVisible({ timeout: 20000 });
    await expect(
      page.locator('[data-testid="missing-info-clarification-panel"]'),
    ).toBeVisible();
    await expect(
      page.locator('div.p-3:has(span:has-text("Assessed Risk Tier"))'),
    ).toContainText(/unassessed/i);

    const generateBtn = page
      .locator('button:has-text("Confirm & Generate Portfolio")')
      .first();
    await expect(generateBtn).toBeDisabled();

    // Answer only missing questions via continuation input
    const followupInput = page.locator(
      '[data-testid="missing-info-clarification-panel"] input[type="text"]',
    );
    await followupInput.fill(
      "₹2 lakh one-time for 5 years to build long-term wealth with moderate risk, full 6-month emergency reserve, beginner.",
    );
    await page.locator('button:has-text("Apply Follow-up")').first().click();

    await expect(
      page.locator('div.p-3:has(span:has-text("Investment Capital"))'),
    ).toContainText("2,00,000", { timeout: 20000 });
    await expect(generateBtn).toBeEnabled();

    // Clear & Reset clears draft
    await page.locator('button:has-text("Clear & Reset")').first().click();
    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).not.toBeVisible();
    await expect(page.locator("textarea")).toHaveValue("");
  });

  test("Module: Failed second analysis clears prior extraction and preserves user text with retry", async ({
    page,
  }) => {
    await ensureOnboardingChooser(page);
    await page
      .locator('button:has-text("Describe your goals to Lucid")')
      .first()
      .click();

    await page.fill(
      "textarea",
      "Invest ₹3.5 lakh for 5 years to build wealth with moderate risk and full emergency reserve.",
    );
    await page
      .locator('button:has-text("Analyze My Requirements")')
      .first()
      .click();
    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).toBeVisible({ timeout: 20000 });

    // Simulate backend Gemini 503 failure on next request
    await page.route("**/api/v1/profile/extract-from-text", async (route) => {
      await route.fulfill({
        status: 503,
        contentType: "application/json",
        body: JSON.stringify({
          detail: "AI extraction temporarily unavailable",
        }),
      });
    });

    const newText = "Invest ₹7 lakh for 8 years with aggressive growth.";
    await page.fill("textarea", newText);
    await page
      .locator('button:has-text("Analyze My Requirements")')
      .first()
      .click();

    const alertBox = page.locator(
      '[role="alert"]:not(#__next-route-announcer__)',
    );
    await expect(alertBox).toBeVisible({ timeout: 10000 });
    await expect(alertBox).toContainText(
      /AI extraction temporarily unavailable/i,
    );
    await expect(
      page.locator('button:has-text("Retry Analysis")'),
    ).toBeVisible();
    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).not.toBeVisible();
    await expect(page.locator("textarea")).toHaveValue(newText);

    await page.unroute("**/api/v1/profile/extract-from-text");
  });

  test("Module: Concurrent out-of-order responses reject stale Request A after Request B completes", async ({
    page,
  }) => {
    await ensureOnboardingChooser(page);
    await page
      .locator('button:has-text("Describe your goals to Lucid")')
      .first()
      .click();

    let callNum = 0;
    await page.route("**/api/v1/profile/extract-from-text", async (route) => {
      callNum += 1;
      const bodyJson = route.request().postDataJSON() || {};
      if (callNum === 1) {
        // Delay Request A so Request B finishes BEFORE A
        await new Promise((r) => setTimeout(r, 900));
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            extraction_id: "ext-old-a",
            draft_id: null,
            request_id: bodyJson.request_id,
            input_revision: bodyJson.input_revision,
            input_fingerprint: "fp-a",
            analysis_mode: "replace",
            extraction_status: "completed",
            completion_status: "awaiting_user_confirmation",
            risk_assessment_status: "assessed_deterministically",
            eligible_for_portfolio_generation: true,
            eligibility_blocking_reasons: [],
            missing_fields: [],
            ambiguous_fields: [],
            conflicting_fields: [],
            clarification_questions: [],
            clarification_items: [],
            validation_warnings: [],
            unsupported_requirements: [],
            sector_preferences: {
              include_sectors: ["Information Technology"],
              exclude_sectors: [],
              sector_preference_mode: "include_only",
            },
            investor_profile_draft: {
              field_evidence: {},
              risk: {
                risk_capacity_status: "high",
                assessed_risk_category: "moderate",
              },
            },
            profile: {},
            saved_profile_diff: [],
            extraction_metadata: {
              llm_used: false,
              llm_status: "deterministic_only",
            },
            summary_text: "Old A",
            prefilled_questionnaire: {},
            extracted_profile: {
              portfolio_name: "Old A",
              investment_amount: 100000,
              horizon_months: 24,
              risk_category: "moderate",
              experience_level: "intermediate",
              knowledge_level: "intermediate",
              emergency_fund_status: "full",
              goal_type: "wealth_creation",
              goal_name: "Wealth Creation",
              target_corpus: 200000,
              preferred_sectors: ["Information Technology"],
              excluded_sectors: [],
              user_prompt: "Old A",
            },
            mapped_option_codes: {},
            fiduciary_notes: [],
            extraction_method: "deterministic_structured_extractor",
          }),
        });
      } else {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            extraction_id: "ext-new-b",
            draft_id: null,
            request_id: bodyJson.request_id,
            input_revision: bodyJson.input_revision,
            input_fingerprint: "fp-b",
            analysis_mode: "replace",
            extraction_status: "completed",
            completion_status: "awaiting_user_confirmation",
            risk_assessment_status: "assessed_deterministically",
            eligible_for_portfolio_generation: true,
            eligibility_blocking_reasons: [],
            missing_fields: [],
            ambiguous_fields: [],
            conflicting_fields: [],
            clarification_questions: [],
            clarification_items: [],
            validation_warnings: [],
            unsupported_requirements: [],
            sector_preferences: {
              include_sectors: [],
              exclude_sectors: ["Information Technology"],
              sector_preference_mode: "exclude_selected",
            },
            investor_profile_draft: {
              field_evidence: {},
              risk: {
                risk_capacity_status: "high",
                assessed_risk_category: "conservative",
              },
            },
            profile: {},
            saved_profile_diff: [],
            extraction_metadata: {
              llm_used: false,
              llm_status: "deterministic_only",
            },
            summary_text: "New B",
            prefilled_questionnaire: {},
            extracted_profile: {
              portfolio_name: "New B",
              investment_amount: 900000,
              horizon_months: 72,
              risk_category: "conservative",
              experience_level: "experienced",
              knowledge_level: "advanced",
              emergency_fund_status: "full",
              goal_type: "capital_preservation",
              goal_name: "Capital Preservation",
              target_corpus: 1800000,
              preferred_sectors: [],
              excluded_sectors: ["Information Technology"],
              user_prompt: "New B",
            },
            mapped_option_codes: {},
            fiduciary_notes: [],
            extraction_method: "deterministic_structured_extractor",
          }),
        });
      }
    });

    await page.fill("textarea", "Invest ₹1 lakh for 2 years include IT.");
    await page
      .locator('button:has-text("Analyze My Requirements")')
      .first()
      .click();

    // Immediately edit prompt while Request A is in flight and start Request B
    await page.fill("textarea", "Invest ₹9 lakh for 6 years exclude IT.");
    await page
      .locator('button:has-text("Analyze My Requirements")')
      .first()
      .click();

    await expect(
      page.locator('[data-testid="nlp-extraction-review"]'),
    ).toBeVisible({ timeout: 5000 });
    await expect(
      page.locator('div.p-3:has(span:has-text("Investment Capital"))'),
    ).toContainText("9,00,000");

    // Wait long enough for slow Request A to resolve and confirm B stays intact (A never overwrites B!)
    await page.waitForTimeout(1100);
    await expect(
      page.locator('div.p-3:has(span:has-text("Investment Capital"))'),
    ).toContainText("9,00,000");
    await expect(
      page.locator('div.p-3:has(span:has-text("Excluded Sectors"))').last(),
    ).toContainText("Information Technology");
    await expect(
      page.locator('div.p-3:has(span:has-text("Preferred Sectors"))').last(),
    ).not.toContainText("Information Technology");

    await page.unroute("**/api/v1/profile/extract-from-text");
  });

  test("Module: 29-year-old software architect shows Age=29, Occupation, Horizon=Not provided, and manual edit locks protect edits", async ({
    page,
  }) => {
    await ensureOnboardingChooser(page);
    await page.locator('button:has-text("Describe your goals to Lucid")').first().click();

    await page.fill("textarea", "I am a 29-year-old software architect");
    await page.locator('button:has-text("Analyze My Requirements")').first().click();

    await expect(page.locator('[data-testid="nlp-extraction-review"]')).toBeVisible({ timeout: 20000 });
    await expect(page.locator('[data-testid="information-understood-summary"]')).toContainText("Age: 29 years");
    await expect(page.locator('[data-testid="information-understood-summary"]')).toContainText(/software architect/i);

    const horizonCard = page.locator('div.p-3:has(span:has-text("Time Horizon"))').first();
    await expect(horizonCard).toContainText("Not provided");
    await expect(horizonCard).not.toContainText("348 Months");
    await expect(horizonCard).not.toContainText("29 Yrs");

    const capCard = page.locator('div.p-3:has(span:has-text("Investment Capital"))').first();
    await expect(capCard).toContainText("Not provided");

    const ageCard = page.locator('div.p-3:has(span:has-text("Age & Personal Profile"))').first();
    await expect(ageCard).toContainText("29 years");
    await expect(ageCard).toContainText(/software architect/i);
    await expect(ageCard).toContainText("Provided");

    await expect(page.locator('button:has-text("Confirm & Generate Portfolio")').first()).toBeDisabled();

    await page.locator('[data-testid="toggle-manual-edit-btn"]').click();
    await page.locator('[data-testid="edit-horizon-years-input"]').fill("5");
    await page.locator('[data-testid="apply-manual-edits-btn"]').click();

    await expect(horizonCard).toContainText("60 Months (5 Yrs)", { timeout: 15000 });
    await expect(horizonCard).toContainText("Edited");
  });
});
