import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const API = process.env.E2E_API_URL ?? `http://localhost:${process.env.E2E_API_PORT ?? (process.env.E2E_USE_COMPOSE === "1" ? 8787 : 8788)}`;

async function expectNoSeriousAxe(page: Page) {
  const results = await new AxeBuilder({ page }).analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious).toEqual([]);
}

test.describe("FreshStart demo", () => {
  test("a run sorts every scenario into the right tray", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: "FreshStart" })).toBeVisible();
    await page.getByRole("button", { name: "Run on the demo inbox" }).click();

    const tray = (name: RegExp) => page.getByRole("region", { name });
    await expect(page.getByRole("status")).toHaveText(/Checked 19 emails: 11 job offers and 8 other emails/, {
      timeout: 60_000,
    });

    // Negatives: fee scam, lookalike in Spam, homoglyph, subdomain, fake disclaimer, 2 injections
    await expect(tray(/^Quarantined/).getByRole("article")).toHaveCount(7);
    await expect(tray(/^Quarantined/).getByText("Blocked: injection")).toHaveCount(2);
    // Positive: the real TCS offer pulled out of Spam
    const rescued = tray(/^Rescued from Spam/).getByRole("article");
    await expect(rescued).toHaveCount(1);
    await expect(rescued.getByText("Moved from Spam to Inbox")).toBeAttached();
    // Positives: verified offers with reminders and a follow-up draft
    const verified = tray(/^Verified offers/);
    await expect(verified.getByRole("article")).toHaveCount(2);
    await expect(verified.getByText(/Calendar reminder for the deadline: 15 Dec/)).toBeVisible();
    await expect(verified.getByText(/Follow-up draft saved .* Not sent\./)).toBeVisible();
    // Grey area: unknown employer is never auto-approved
    await expect(tray(/^Needs a look/).getByRole("article")).toHaveCount(1);

    await expectNoSeriousAxe(page);
  });

  test("offers page shows deadlines; audit page is append-only and accessible", async ({ page }) => {
    await page.goto("/offers");
    await expect(page.getByRole("heading", { level: 1, name: "Verified Offers & Deadlines" })).toBeVisible();
    await expectNoSeriousAxe(page);

    await page.goto("/audit");
    await expect(page.getByRole("heading", { level: 1, name: "Audit Trail" })).toBeVisible();
    await expectNoSeriousAxe(page);
  });

  test("kill switch stops with one press, then is re-armed by token", async ({ page, request }) => {
    await page.goto("/");
    const trace = page.getByRole("complementary", { name: "Agent trace" });
    await expect(trace).toBeVisible();
    await expect(trace).toHaveAttribute("aria-live", "polite");

    const killResponse = page.waitForResponse((r) => r.url().endsWith("/kill") && r.request().method() === "POST");
    await page.getByRole("button", { name: "Emergency Kill Switch" }).click();
    const stopped = page.getByRole("button", { name: "STOPPED" });
    await expect(stopped).toBeVisible();
    await expect(stopped).toBeDisabled();
    await expectNoSeriousAxe(page);

    // New runs are refused while locked...
    expect((await request.post(`${API}/runs`, { data: { mailbox: "fixture" } })).status()).toBe(423);
    // ...until whoever pressed it re-arms with the one-time token (leaves the stack usable).
    await killResponse;
    await page.getByRole("button", { name: "Re-arm with your one-time token" }).click();
    await expect(page.getByRole("button", { name: "Emergency Kill Switch" })).toBeEnabled();
    expect((await request.get(`${API}/health`)).status()).toBe(200);
    const run = await request.post(`${API}/runs`, { data: { mailbox: "fixture" } });
    expect(run.status()).toBe(200);
  });
});
