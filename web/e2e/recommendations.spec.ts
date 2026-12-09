import {test, expect} from "playwright/test";

test("select a live suggestion, revisit personalized jobs and reset the dashboard", async ({page}) => {
  await page.goto("/jobs");
  const form = page.getByRole("search", {name: "Bộ lọc việc làm"});
  const field = form.getByRole("combobox", {name: "Từ khóa", exact: true});
  await form.getByLabel("Cấp độ").selectOption("mid");
  await field.fill("pyt");
  await expect(form.getByRole("option").first()).toContainText("Python");
  await field.press("Escape");
  await expect(field).toHaveAttribute("aria-expanded", "false");
  await field.fill("pyth");
  await expect(form.getByRole("option").first()).toContainText("Python");
  await field.press("ArrowDown");
  await field.press("Enter");
  await expect(page).toHaveURL(/query=Python&level=mid/);
  await page.goto("/");
  const panel = page.getByRole("region", {name: "Việc làm gợi ý"});
  await expect(panel).toContainText("Python · mid");
  await expect(panel.locator(".job-row").first()).toBeVisible();
  await expect(panel.locator(".match-reason").first()).toContainText(/Khớp|từ khóa/);
  await page.reload();
  await expect(panel).toContainText("Python · mid");
  await panel.getByRole("button", {name: "Xóa lựa chọn"}).click();
  await expect(panel).toContainText("đa dạng nhà tuyển dụng");
  await expect(panel.locator(".job-row").first()).toBeVisible();
});

test("suggestion failure keeps literal search available, empty matches stay empty", async ({page}) => {
  await page.route("**/api/discovery/suggestions?**", r => r.fulfill({status: 503, body: ""}));
  await page.goto("/");
  const field = page.getByRole("combobox", {name: "Từ khóa tìm việc toàn trang"});
  await field.fill("x-NoSuchRole-C++");
  await expect(page.getByText("Gợi ý tạm gián đoạn.", {exact: false})).toBeVisible();
  await field.press("Enter");
  await expect(page).toHaveURL(/query=x-NoSuchRole-C%2B%2B/);
  await page.goto("/");
  await expect(page.getByRole("region", {name: "Việc làm gợi ý"})).toContainText("Chưa có tin đang mở phù hợp");
});

test("retry failed personalized results without losing the search", async ({page}) => {
  await page.goto("/jobs");
  const field = page.getByRole("combobox", {name: "Từ khóa", exact: true});
  await field.fill("Python");
  await field.press("Enter");
  await expect(page).toHaveURL(/query=Python$/);
  await page.route("**/api/discovery/jobs?query=Python", r => r.fulfill({status: 503, body: ""}), {times: 1});
  await page.goto("/");
  const panel = page.getByRole("region", {name: "Việc làm gợi ý"});
  await panel.getByRole("button", {name: "Thử lại"}).click();
  await expect(panel.locator(".job-row").first()).toBeVisible();
  await expect(panel.getByRole("link", {name: "Xem kết quả tìm kiếm"})).toHaveAttribute("href", "/jobs?query=Python");
});
