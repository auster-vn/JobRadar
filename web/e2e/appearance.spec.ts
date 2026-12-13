import {expect, test} from "playwright/test";

test("theme follows the system and remembers a manual choice across routes", async ({page}) => {
  await page.emulateMedia({colorScheme: "dark"});
  await page.goto("/");
  await page.getByRole("button", {name: "Chuyển sang giao diện sáng"}).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.goto("/market");
  await expect(page.getByRole("button", {name: "Chuyển sang giao diện tối"})).toBeVisible();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});
