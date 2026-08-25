import { expect, test } from "@playwright/test";

test("renders the NomadGrid traveller experience", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/road travel/i);
  await expect(page.getByRole("region", { name: "NomadGrid product domains" })).toBeVisible();
  await expect(page.getByText("PARK", { exact: true })).toBeVisible();
  await expect(page.getByText("EXPLORE", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: /start with how you actually travel/i })).toBeVisible();
  await expect(page.getByRole("heading", { name: /no single badge pretending to mean everything/i })).toBeVisible();
});

test("journey planning remains the primary action", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("link", { name: /build my journey/i })).toBeVisible();
  await expect(page.getByRole("form", { name: "Plan a road journey" })).toBeVisible();
  await expect(page.getByText("Road trip", { exact: true })).toBeVisible();
  await expect(page.getByText("Camper / RV", { exact: true })).toBeVisible();
});

test("renders the corridor pilot workflow without requiring live API data", async ({ page }) => {
  await page.goto("/pilot");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/first real journeys/i);
  await expect(page.getByRole("region", { name: "Pilot workflow" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Start pilot onboarding" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open journey console" })).toBeVisible();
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

test("mobile navigation is usable without hover", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const button = page.getByRole("button", { name: "Open navigation" });
  await expect(button).toBeVisible();
  await button.click();
  await expect(page.getByRole("navigation", { name: "Mobile navigation" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Bookings", exact: true }).last()).toBeVisible();
});
