import {expect, test} from "playwright/test";

test("salary workflow remains usable on mobile", async ({page}) => {
  await page.goto("/salary");
  await page.getByLabel("Khu vực").selectOption("Ha Noi");
  const prediction = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      response.url().includes("/api/salary/predict") &&
      response.status() === 200,
  );
  await page.getByRole("button", {name: "Tính mức lương thị trường"}).click();
  const result = (await (await prediction).json()) as {salary_estimate: number};
  const millions = `${Math.round(result.salary_estimate / 100_000) / 10}M`;

  await expect(page.getByText(millions).first()).toBeVisible();
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    )
    .toBe(true);
  await page.screenshot({path: "test-results/salary-mobile.png", fullPage: true});
});

test("mobile navigation opens the personal pages and restores focus on Escape", async ({page}) => {
  await page.goto("/");
  const navigation = page.getByRole("navigation", {name: "Điều hướng di động"});
  const more = navigation.getByRole("button", {name: "Thêm"});
  const menu = page.getByRole("dialog", {name: "Thêm"});

  await more.click();
  await expect(menu).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(more).toBeFocused();

  for (const [label, path] of [["Báo cáo tuyển dụng", "/reports"], ["Hồ sơ", "/profile"], ["Thông báo", "/alerts"]]) {
    await more.click();
    await menu.getByRole("link", {name: label}).click();
    await expect(page).toHaveURL(new RegExp(path + "$"));
    await expect(menu).toBeHidden();
  }
});

test("mobile suggestions fit the screen and support tapping a term", async ({page}) => {
  await page.setViewportSize({width: 320, height: 780});
  await page.goto("/");
  const field = page.getByRole("combobox", {name: "Từ khóa tìm việc toàn trang"});
  await field.fill("pyth");
  const first = page.getByRole("option").first();
  await expect(first).toContainText("Python");
  const box = await first.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.x).toBeGreaterThanOrEqual(0);
  expect(box!.x + box!.width).toBeLessThanOrEqual(320);
  await first.tap();
  await expect(page).toHaveURL(/query=Python$/);
});
