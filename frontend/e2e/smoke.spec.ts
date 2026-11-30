import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test("home page explains the product and passes axe", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "FreshStart" })).toBeVisible();
  await expect(page.getByText("No fake offer gets in. No real one gets missed.")).toBeVisible();
  await expect(page.getByRole("complementary", { name: "Agent trace" })).toBeVisible();

  const results = await new AxeBuilder({ page }).analyze();
  const seriousOrCritical = results.violations.filter(
    (v) => v.impact === "serious" || v.impact === "critical",
  );
  expect(seriousOrCritical).toEqual([]);
});
