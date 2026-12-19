import { test, expect, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

async function click(page: Page, name: string | RegExp) {
  await page
    .getByRole("button", { name, exact: typeof name === "string" })
    .click();
}
async function capture(page: Page, name: string) {
  if (!process.env.TL_SHOTS) return;
  await page.evaluate(() => document.fonts.ready);
  await page.mouse.move(1, 1);
  await page.screenshot({
    path: resolve(process.env.TL_SHOTS, name + ".png"),
    animations: "disabled",
    fullPage: name !== "answer" && name !== "mobile-import",
  });
}
async function fits(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth + 1,
    ),
  ).toBeTruthy();
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "RFQ-2419" })).toBeVisible();
});
test("review, evidence, comparison, localization and keyboard", async ({
  page,
}) => {
  await expect(
    page.getByText("有 2 个候选符合已列要求，请确认材质 / 等级。"),
  ).toBeVisible();
  await capture(page, "workbench-zh");
  await click(page, "切换候选料号");
  await click(page, /SC-0620-A4/);
  await expect(page.getByText("A4-70", { exact: true })).toBeVisible();
  await click(page, "原文依据");
  await expect(page.getByText(/catalog.csv · 第 3 行/)).toBeVisible();
  await click(page, "Agent 轨迹");
  await expect(page.getByText("check_remainder")).toBeVisible();
  await click(page, /规格冲突 2/);
  await expect(page.getByText(/询价要求 35 mm/)).toBeVisible();
  await click(page, /全部 8/);
  await page.keyboard.press("ArrowUp");
  await expect(page.getByRole("button", { name: "确认匹配" })).toBeVisible();
  await click(page, "搜索询价行");
  await page.getByPlaceholder("按原文、行号或料号搜索").fill("M4x999");
  await expect(page.getByText("没有匹配的询价行")).toBeVisible();
  await click(page, "清除筛选");
  await click(page, "Switch to English");
  await expect(page.getByText("Specification review")).toBeVisible();
  await click(page, /03 Socket head/);
  await capture(page, "workbench-en");
  await expect(page.getByText(/The buyer requested 35 mm/)).toBeVisible();
  await click(page, "Catalog");
  await page.getByRole("textbox", { name: "Search catalog" }).fill("CS-0516");
  await expect(page.getByText("CS-0516-A2", { exact: true })).toBeVisible();
  await click(page, "M6 x 20 socket cap");
  await expect(page.getByText(/Filtered by recognized fields/)).toBeVisible();
  await expect(page.getByText("SC-0620-A4", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await fits(page);
});
test("bounded answer, draft and downloadable ZIP", async ({ page }) => {
  await click(page, "问 AI");
  await click(page, "为什么是这个结果？");
  await expect(page.getByText(/目录中有 A2-70、A4-70/).last()).toBeVisible({
    timeout: 18000,
  });
  await capture(page, "answer");
  await click(page, "关闭");
  await click(page, /追问草稿/);
  const letter = await page.getByLabel("英文邮件").inputValue();
  expect(letter).toContain("35 mm");
  expect(letter).not.toContain("Line 02");
  await click(page, "关闭");
  await click(page, "导出结果");
  const event = page.waitForEvent("download");
  await click(page, "下载 ZIP");
  const download = await event;
  const data = await readFile(await download.path());
  expect(data.slice(0, 2).toString()).toBe("PK");
  expect(data.includes(Buffer.from("review.xlsx"))).toBeTruthy();
  expect(data.includes(Buffer.from("buyer-questions.txt"))).toBeTruthy();
});
test("compact and mobile layouts", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await capture(page, "laptop");
  const last = page.getByRole("button", { name: /08 Socket cap/ });
  const rect = await last.boundingBox();
  const footer = await page.getByText("共 8 行").boundingBox();
  expect(rect!.y + rect!.height).toBeLessThanOrEqual(footer!.y + 1);
  for (const width of [1024, 961, 850, 600, 390, 360]) {
    await page.setViewportSize({ width, height: 844 });
    await fits(page);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText("规格核对")).not.toBeVisible();
  await click(page, /03 Socket head/);
  await expect(page.getByText(/询价要求 35 mm/)).toBeVisible();
  await capture(page, "mobile");
  await click(page, "下一行");
  await expect(page.getByRole("button", { name: "确认匹配" })).toBeVisible();
  await click(page, "返回明细");
  await expect(page.getByText("规格核对")).not.toBeVisible();
  await click(page, "新建核对");
  await fits(page);
  await capture(page, "mobile-import");
});
test("text import, review, history, reopen and remove this test copy", async ({
  page,
}) => {
  await click(page, "新建核对");
  await page.getByLabel("核对名称").fill("TEST-552");
  await page
    .getByLabel("询价原文")
    .fill("M6x20 SHCS A4-70 150 pcs\nHex nut M8 DIN934 25 pcs");
  await page.getByLabel("使用示例目录").check();
  await click(page, "预览数据");
  await expect(page.getByText("150 pcs")).toBeVisible();
  await click(page, "开始核对");
  await expect(page.getByRole("heading", { name: "TEST-552" })).toBeVisible();
  await click(page, "确认匹配");
  await page.getByLabel("内部备注").fill("Test only");
  await click(page, "确认已复核");
  await expect(page.getByText("已复核 Test only")).toBeVisible();
  await page.reload();
  await expect(page.getByText("已复核 Test only")).toBeVisible();
  await click(page, "重新处理");
  await click(page, "撤回标记");
  await click(page, "历史记录");
  await click(page, "删除核对 TEST-552");
  await click(page, "确认删除");
  await expect(page.getByRole("heading", { name: "RFQ-2419" })).toBeVisible();
});
test("two CSV files through the upload screen", async ({ page }) => {
  await click(page, "新建核对");
  await page.getByLabel("核对名称").fill("TEST-FILES");
  await click(page, "上传文件");
  const inputs = page.locator("input[type=file]");
  await inputs.nth(0).setInputFiles("../examples/rfq.csv");
  await inputs.nth(1).setInputFiles("../examples/catalog.csv");
  await click(page, "预览数据");
  await expect(page.getByText("8 行询价 · 35 条目录")).toBeVisible();
  await click(page, "开始核对");
  await expect(page.getByRole("heading", { name: "TEST-FILES" })).toBeVisible();
  await click(page, "历史记录");
  await click(page, "删除核对 TEST-FILES");
  await click(page, "确认删除");
  await expect(page.getByRole("heading", { name: "RFQ-2419" })).toBeVisible();
});
