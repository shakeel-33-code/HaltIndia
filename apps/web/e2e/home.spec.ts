import { expect, test } from "@playwright/test";

test("renders the NomadGrid product shell", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/road travel/i);
  await expect(page.getByRole("region", { name: "NomadGrid product domains" })).toBeVisible();
  await expect(page.getByText("PARK", { exact: true })).toBeVisible();
  await expect(page.getByText("EXPLORE", { exact: true })).toBeVisible();
});

test("critical accessibility semantics and keyboard focus work", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("main")).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);

  await page.keyboard.press("Tab");
  const focused = page.locator(":focus");
  await expect(focused).toBeVisible();
  await expect(focused).toHaveAttribute("href", "#main");

  const unlabeledImages = await page.locator("img:not([alt])").count();
  expect(unlabeledImages).toBe(0);
});
