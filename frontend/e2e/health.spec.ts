import { expect, test } from "@playwright/test";

test("health page shows the API as operational", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1, name: "Estado del sistema" })).toBeVisible();
  await expect(page.getByText("Operativo")).toBeVisible();
  await expect(page.getByText("Versión")).toBeVisible();
});
