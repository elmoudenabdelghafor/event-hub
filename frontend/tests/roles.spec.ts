import { test, expect, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";

// Run against the local Compose stack only. No credentials in source or screenshots.
test("organizer onboarding through ticket check-in", async ({
  browser,
  baseURL,
}) => {
  test.skip(
    process.env.TEST_WORKSPACES !== "1",
    "Opt in to writing demo records",
  );
  test.setTimeout(90000);
  if (baseURL !== "http://127.0.0.1:5173")
    throw new Error("Local Compose only");
  const tag = randomUUID().slice(0, 8);
  const company = "Studio " + tag;
  const event = "Gnaoua Nights " + tag;
  const password = randomUUID();
  const email = (who: string) => who + tag + "@example.com";
  function operator(input: string) {
    return execFileSync(
      "docker",
      ["compose", "exec", "-T", "gateway", "python", "-"],
      {
        input:
          'import os\nassert os.environ["AUTH_URL"]=="http://auth:9999"\n' +
          input,
        encoding: "utf8",
      },
    ).trim();
  }
  const root = operator(
    'from gateway.provider import Credentials, provision\nprint(provision(Credentials(email="' +
      email("root") +
      '",password="' +
      password +
      '"),"platform_admin"))',
  );
  async function login(who: string, mobile = false) {
    const page = await browser.newPage({
      baseURL,
      ...(who === "buyer" && process.env.RECORD_DEMO
        ? { recordVideo: { dir: "../.venv/video", size: { width: 1260, height: 864 } } }
        : {}),
      viewport: { width: mobile ? 390 : 1400, height: 960 },
      permissions: ["clipboard-read", "clipboard-write"],
    });
    page.on("dialog", (dialog) => dialog.accept());
    page.on("pageerror", (error) => console.log(error.message));
    page.on("response", (r) => {
      if (r.status() >= 400) console.log(r.status(), r.url());
    });
    await page.goto(who === "buyer" ? "/register" : "/login");
    await page.getByLabel("Email address").fill(email(who));
    await page.locator("input[name=password]").fill(password);
    if (who === "buyer")
      await page.locator("input[name=confirm]").fill(password);
    await page.locator("form button.primary").click();
    await expect(page.locator("summary").first()).toBeVisible();
    return page;
  }
  async function shot(p: Page, name: string) {
    await p.waitForTimeout(300);
    await p.screenshot({ path: "../.venv/" + name + ".jpg", quality: 80 });
    expect(
      await p.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(p.viewportSize()!.width);
  }
  try {
    const admin = await login("root");
    await admin.getByText("New organization", { exact: true }).click();
    await admin.getByLabel("Company name").fill(company);
    await admin.getByLabel("Brand name").fill(company);
    await admin.locator("[name=email]").fill(email("manager"));
    await admin.locator("[name=password]").fill(password);
    await admin.getByText("Create organization").click();
    await expect(admin.getByText(company, { exact: true })).toBeVisible();
    const manager = await login("manager");
    await manager.getByText("Create event", { exact: true }).click();
    await manager.getByLabel("Event title").fill(event);
    await manager.getByLabel("City").fill("Marrakech");
    await manager.getByLabel("Category").fill("Music");
    await manager.getByLabel(/Start time/).fill("2031-05-01T19:00");
    await manager
      .getByLabel("Description")
      .fill("A night of live music and percussion.");
    await manager.getByText("Create draft").click();
    await manager.getByLabel("Ticket name").fill("General");
    await manager.getByLabel("Price (MAD)").fill("180");
    await manager.getByLabel("Capacity").fill("20");
    await manager.getByText("Add ticket type").click();
    await expect(manager.getByText("Ticket type added.")).toBeVisible();
    await manager.getByText("Done", { exact: true }).click();
    await manager.getByText("Team", { exact: true }).click();
    await manager.locator("input[name=email]").fill(email("staff"));
    await manager.locator("input[name=password]").fill(password);
    await manager.getByRole("button", { name: "Create staff account" }).click();
    await expect(manager.getByText(email("staff"))).toBeVisible();
    await manager.getByText("Settings", { exact: true }).click();
    await manager.getByLabel("Fee (%)").fill("3");
    await manager.getByText("Save settings").click();
    await expect(manager.getByText("Settings saved.")).toBeVisible();
    await admin.goto("/dashboard");
    await admin.getByLabel("Find event").fill(tag);
    const review = admin.locator(".row").filter({ hasText: event });
    await review.getByText("Approve", { exact: true }).click();
    await expect(review.getByText("published", { exact: true })).toBeVisible();
    await shot(admin, "admin");
    const buyer = await login("buyer");
    await buyer.getByLabel("Search events").fill(tag);
    if (process.env.RECORD_DEMO) await buyer.waitForTimeout(1500);
    await buyer.getByText(event, { exact: true }).click();
    await buyer.getByText("Get tickets").click();
    await buyer.getByLabel("More tickets").click();
    await shot(buyer, "reserve");
    if (process.env.RECORD_DEMO) await buyer.waitForTimeout(1600);
    await buyer.getByText("Reserve for 10 minutes").click();
    await expect(buyer.getByText(/Time left/)).toBeVisible();
    if (process.env.RECORD_DEMO) await buyer.waitForTimeout(1800);
    await buyer.getByText("Pay 360 MAD").click();
    await expect(buyer.getByText("Your tickets")).toBeVisible({
      timeout: 20000,
    });
    await expect(buyer.locator(".pass")).toHaveCount(2);
    if (process.env.RECORD_DEMO) await buyer.waitForTimeout(2400);
    const [pdf] = await Promise.all([
      buyer.waitForEvent("download"),
      buyer.getByText("PDF", { exact: true }).first().click(),
    ]);
    expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);
    const png = await buyer.locator(".pass>svg").first().screenshot();
    await buyer.locator("header .worklink").click();
    await buyer.reload();
    await expect(buyer.getByRole("heading", {name: event, exact: true})).toBeVisible();
    await shot(buyer, "wallet");
    if (process.env.RECORD_DEMO) {
      await buyer.waitForTimeout(1800);
      const video = buyer.video()!;
      await buyer.close();
      await video.saveAs("../docs/booking-demo.webm");
    }
    await manager.goto("/dashboard");
    await expect(manager.getByText(/2 sold/)).toBeVisible();
    await shot(manager, "organizer");
    const staff = await login("staff", true);
    await expect(staff.getByText("Settings", { exact: true })).toHaveCount(0);
    await staff.getByRole("button", { name: "Check-in" }).first().click();
    await staff
      .locator("input[type=file]")
      .setInputFiles({
        name: "ticket.png",
        mimeType: "image/png",
        buffer: png,
      });
    await expect(staff.getByText(/Code scanned/)).toBeVisible();
    const code = await staff.locator("textarea").inputValue();
    await staff.getByText("Confirm check-in").click();
    await expect(staff.getByText(/Checked in successfully/)).toBeVisible();
    await staff.locator("textarea").fill(code);
    await staff.getByText("Confirm check-in").click();
    await expect(staff.getByText("Already checked in")).toBeVisible();
    await shot(staff, "scanner");
    await manager.getByText("Team", { exact: true }).click();
    await manager.getByText("Remove", { exact: true }).click();
    await expect(manager.getByText("Access removed.")).toBeVisible();
    await admin.getByRole("button", { name: "Users", exact: true }).click();
    await admin.getByLabel("Find user").fill(email("buyer"));
    await admin
      .getByRole("button", { name: "Block", exact: true })
      .click({ timeout: 10000 });
    await admin.getByRole("button", { name: "Unblock", exact: true }).click();
    await expect(
      admin.getByRole("button", { name: "Block", exact: true }),
    ).toBeVisible();
    await admin.getByRole("button", { name: "Events", exact: true }).click();
    await admin.getByLabel("Find event").fill(tag);
    await review.getByText("Suspend").click();
    await expect(review.getByText("suspended", { exact: true })).toBeVisible();
    await review.getByText("Remove").click();
    await expect(review.getByText("cancelled", { exact: true })).toBeVisible();
  } finally {
    if (/^[a-f0-9-]{36}$/.test(root))
      operator(
        'import httpx,jwt,time\nfrom gateway.provider import secret\nkey=jwt.encode({"role":"service_role","exp":int(time.time())+60},secret(),algorithm="HS256")\nhttpx.delete("http://auth:9999/admin/users/' +
          root +
          '",headers={"Authorization":"Bearer "+key}).raise_for_status()',
      );
  }
});
