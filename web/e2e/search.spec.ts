import {expect, test} from "playwright/test";

test("job search links preserve filters through editing, reload and Back", async ({page}) => {
  await page.goto("/");
  const globalQuery = page.getByRole("searchbox", {name: "Từ khóa tìm việc toàn trang"});
  await globalQuery.fill("Python");
  await globalQuery.press("Enter");
  await expect(page).toHaveURL(/\/jobs\?query=Python$/);

  const form = page.getByRole("search", {name: "Bộ lọc việc làm"});
  await expect(form.getByLabel("Từ khóa")).toHaveValue("Python");
  await form.getByLabel("Cấp độ").selectOption("mid");
  await form.getByLabel("Khu vực").selectOption("Ha Noi");
  await form.getByRole("button", {name: "Lọc kết quả"}).click();
  await expect(page).toHaveURL(/query=Python&level=mid&location=Ha\+Noi$/);
  await page.reload();
  await expect(form.getByLabel("Cấp độ")).toHaveValue("mid");
  await expect(form.getByLabel("Khu vực")).toHaveValue("Ha Noi");

  await globalQuery.fill("C++");
  await globalQuery.press("Enter");
  await expect(page).toHaveURL(/query=C%2B%2B&level=mid&location=Ha\+Noi$/);
  await expect(form.getByLabel("Từ khóa")).toHaveValue("C++");
  await page.goBack();
  await expect(form.getByLabel("Từ khóa")).toHaveValue("Python");
  await expect(globalQuery).toHaveValue("Python");
});
