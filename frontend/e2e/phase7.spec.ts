/**
 * The cooking experience. Guided-cooking tests use the demo backend; the assistant and photo comparison
 * run against the APP_MODE=aws backend on 8101, whose Bedrock is the local fake with canned replies.
 */
import { expect, type Page, test } from "@playwright/test";
import path from "node:path";

const video = path.resolve(__dirname, "../../backend/.data-e2e-aws/cooking.mp4");
const halwa = "/recipes/gajar-ka-halwa";
const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");

test.describe("guided cooking", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(`${halwa}/cook`, { waitUntil: "networkidle" });
  });

  const saved = (page: Page) => page.waitForResponse((r) => r.url().endsWith("/cooking") && r.ok());

  test("leaving and coming back opens at the same step", async ({ page }) => {
    for (let i = 0; i < 2; i++) {
      await Promise.all([saved(page), page.getByRole("button", { name: "Next step" }).click()]);
    }
    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByTestId("step-count")).toHaveText("Step 3 of 7");
    await expect(page.getByText("opened where you left off")).toBeVisible();

    await Promise.all([saved(page), page.getByRole("button", { name: "Start from step 1" }).click()]);
    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByTestId("step-count")).toHaveText("Step 1 of 7");
    await expect(page.getByText("opened where you left off")).toHaveCount(0);
  });

  test("a step shows its andaaz moment, as a reading until the family answers", async ({ page }) => {
    await Promise.all([saved(page), page.getByRole("button", { name: "Next step" }).click()]);
    const moments = page.getByTestId("step-moments");
    await expect(moments).toContainText("thoda sa");
    await expect(moments).toContainText("One heaped scoop from a small steel spoon");
    await expect(moments).toContainText("Nobody has confirmed it yet");

    await page.goto(`${halwa}/understood`, { waitUntil: "networkidle" });
    await page.getByRole("button", { name: "Enter the measurement" }).click();
    await page.getByLabel("Amount", { exact: true }).fill("2");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByTestId("decision")).toBeVisible();

    await page.goto(`${halwa}/cook`, { waitUntil: "networkidle" });
    await expect(page.getByTestId("step-moments")).toContainText("2 spoons");
    await expect(page.getByTestId("step-moments")).toContainText("From your family");
  });
});

test.describe("with AI switched on", () => {
  test.beforeEach(async ({ page }) => {
    test.setTimeout(90_000);
    await page.route("http://localhost:8100/**", (route) =>
      route.continue({ url: route.request().url().replace(":8100/", ":8101/") }),
    );
    await page.goto("/upload", { waitUntil: "networkidle" });
    await page.getByLabel("Choose a cooking video").setInputFiles(video);
    await page.getByLabel("Recipe name").fill("Cheeni wala ghee");
    await page.getByLabel("Cook’s name").fill("Kamla");
    await page.getByLabel(/What do you call them/).fill("Nani");
    await page.getByLabel("Language").selectOption("Hinglish");
    await page.getByLabel("Regional cuisine").selectOption("North Indian");
    await page.getByRole("checkbox").check();
    await page.getByRole("button", { name: "Save and start processing" }).click();
    await expect(page.getByTestId("job-status")).toHaveText("Recipe ready", { timeout: 45_000 });
    await page.getByRole("link", { name: "Open the recipe" }).click();
    await page.getByRole("link", { name: "Start cooking" }).click();
    await expect(page.getByTestId("step-count")).toHaveText("Step 1 of 2");
  });

  test("the assistant says where the question goes, cites a step, and drops what nobody said", async ({ page }) => {
    await page.getByRole("button", { name: "Ask" }).click();
    const sheet = page.getByRole("dialog");
    await expect(sheet).toContainText("sent to Amazon Bedrock");
    await page.getByLabel("Your question").fill("What goes in first?");
    await page.getByRole("button", { name: "Send question" }).click();

    const messages = page.getByTestId("assistant-messages");
    await expect(messages).toContainText("Add the ghee first, two spoons of it.");
    // The fake model also said "7 minutes" and "40 grams".
    await expect(messages).toContainText("[time not stated]");
    await expect(messages).not.toContainText("40 grams");
    await expect(messages.getByRole("button", { name: /Step 1 at/ })).toBeVisible();
    await expect(messages.getByRole("button", { name: /Step 99/ })).toHaveCount(0);
  });

  test("a photo of the pan is compared with the family’s video", async ({ page }) => {
    await page.getByRole("button", { name: "Check my pan" }).click();
    await expect(page.getByText("sends this photo and one frame from your video to Amazon Bedrock")).toBeVisible();
    await page.getByTestId("compare-file").setInputFiles({ name: "pan.png", mimeType: "image/png", buffer: png });

    const request = page.waitForRequest((r) => r.url().includes("/compare?step=1") && r.method() === "POST");
    await page.getByRole("button", { name: "Compare with the video" }).click();
    expect((await request).headers()["content-type"]).toBe("image/jpeg");

    const result = page.getByTestId("compare-result");
    await expect(result).toContainText("Looks a bit different");
    await expect(result).toContainText("your pan is paler");
    await expect(result).not.toContainText("safe to eat");
  });
});
