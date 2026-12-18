import { expect, test } from "@playwright/test";
import { randomUUID } from "node:crypto";

for (const width of [1440, 768, 390, 320]) {
  test("discover, filter and save at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 920 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Atlas Sound Festival" }).first(),
    ).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.getByRole("button", { name: "Next event" }).click();
    await page.getByText("View event").click();
    await expect(page.getByRole("dialog")).toContainText("Atlantic Surf Open");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Sports", exact: true }).click();
    await page.getByLabel("City", { exact: true }).selectOption("Taghazout");
    await expect(page.locator(".card")).toHaveCount(1);
    await page.getByLabel("Save Atlantic Surf Open").click();
    await page.getByRole("link", { name: "Saved events" }).click();
    await page.reload();
    await expect(page.locator(".card")).toHaveCount(1);
    await page.getByLabel("Unsave Atlantic Surf Open").click();
    await expect(page.getByText("No saved events yet")).toBeVisible();
    await page.getByRole("link", { name: "Explore events" }).click();
    await page.getByLabel("Search events").fill("Jazz");
    await expect(page.locator(".card")).toHaveCount(1);
    await page.getByLabel("Search events").fill("no such event 424242");
    await expect(page.getByText("No matching events")).toBeVisible();
    await page.getByText("Clear filters").click();
    await page.getByText("Show more events").click();
    expect(await page.locator(".card").count()).toBeGreaterThan(8);
  });
}

test("local account lifecycle", async ({ page }) => {
  test.skip(
    process.env.TEST_REGISTRATION !== "1",
    "Opt in to create a synthetic local attendee",
  );
  const email = randomUUID() + "@example.com";
  const password = randomUUID();
  await page.goto("/register");
  await page.getByLabel("Email address").fill(email);
  await page.getByPlaceholder("At least 10 characters").fill(password);
  await page.getByLabel("Confirm password").fill("wrong");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert")).toContainText("do not match");
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.locator("summary")).toContainText("attendee");
  await page.reload();
  await page.locator("summary").click();
  await page.getByText("Log out").click();
  await page.getByRole("link", { name: "Log in" }).click();
  await page.getByLabel("Email address").fill(email);
  await page.getByPlaceholder("Your password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.locator("summary")).toContainText("attendee");
  await page.locator("summary").click();
  await page.getByText("Log out").click();
  expect(
    await page.evaluate(() => sessionStorage.getItem("eventhub.session")),
  ).toBeNull();
});
