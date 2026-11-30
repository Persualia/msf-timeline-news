import { expect, test } from "@playwright/test";

test("navigation leads to the on-this-day page", async ({ page }) => {
  await page.goto("/");

  await page
    .getByRole("navigation", { name: "Secciones" })
    .getByRole("link", { name: "Tal día como hoy" })
    .click();

  await expect(page.getByRole("heading", { level: 1, name: "Tal día como hoy" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Tal día como hoy" })).toHaveAttribute(
    "aria-current",
    "page",
  );
});

test("the date in the URL picks the edition and its front page", async ({ page }) => {
  await page.goto("/tal-dia-como-hoy?date=2020-03-08");

  await expect(page.getByRole("button", { name: /8 de marzo de 2020/ })).toBeVisible();
  const paper = page.frameLocator('iframe[title^="Portada de MSF Times"]');
  await expect(paper.getByRole("heading", { level: 1, name: "MSF Times" })).toBeVisible();
  await expect(paper.getByText("Domingo, 8 de marzo de 2020")).toBeVisible();
  await expect(page.getByRole("link", { name: "Abrir HTML" })).toHaveAttribute(
    "href",
    "/api/on-this-day/paper?date=2020-03-08&paper=sepia",
  );
  await expect(page.getByRole("button", { name: "Generar PDF" })).toBeDisabled();
});

test("the preview ends where the paper does, whatever its number of sheets", async ({ page }) => {
  // With the real archive 8 March has an inside page; on an empty database it is one sheet.
  await page.goto("/tal-dia-como-hoy?date=2020-03-08");
  const frame = page.locator('iframe[title^="Portada de MSF Times"]');
  await expect(
    page.frameLocator("iframe").getByRole("heading", { name: "MSF Times" }).first(),
  ).toBeVisible();

  const gap = () =>
    frame.evaluate((element) => {
      const iframe = element as HTMLIFrameElement;
      const document = iframe.contentDocument as Document;
      const sheets = [...document.querySelectorAll(".sheet")];
      const last = sheets[sheets.length - 1] as HTMLElement;
      const scale = iframe.getBoundingClientRect().width / iframe.offsetWidth;
      const paperBottom =
        iframe.getBoundingClientRect().top + last.getBoundingClientRect().bottom * scale;
      const preview = (iframe.parentElement as HTMLElement).getBoundingClientRect();
      return Math.abs(preview.bottom - paperBottom);
    });
  await expect.poll(gap).toBeLessThan(3);

  await page.getByRole("button", { name: "Día siguiente" }).click();
  await expect(frame).toHaveAttribute("src", /date=2020-03-09/);
  await expect(page.frameLocator("iframe").getByText("Lunes, 9 de marzo de 2020")).toBeVisible();
  await expect.poll(gap).toBeLessThan(3);
});

test("moving a day and switching paper update the shareable URL", async ({ page }) => {
  await page.goto("/tal-dia-como-hoy?date=2020-03-08");

  await page.getByRole("button", { name: "Día siguiente" }).click();
  await expect(page).toHaveURL(/date=2020-03-09/);
  await expect(page.getByRole("button", { name: /9 de marzo de 2020/ })).toBeVisible();

  await page.getByRole("radio", { name: "Papel blanco" }).click();
  await expect(page).toHaveURL(/paper=white/);
  await expect(page.locator("iframe")).toHaveAttribute("src", /date=2020-03-09&paper=white/);

  await page.getByRole("button", { name: "Hoy", exact: true }).click();
  await expect(page).not.toHaveURL(/date=2020-03-09/);
});
