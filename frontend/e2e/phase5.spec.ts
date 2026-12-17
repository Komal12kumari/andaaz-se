/**
 * Video in, recipe out, through the real UI and the real pipeline.
 *
 * These run against a second backend in APP_MODE=aws whose AWS endpoints are a local fake
 * (backend/tests/e2e_aws_server.py). Transcript and model output are canned; everything else is real.
 */
import { expect, type Page, test } from "@playwright/test";
import path from "node:path";

const video = path.resolve(__dirname, "../../backend/.data-e2e-aws/cooking.mp4");

test.beforeEach(async ({ page }) => {
  // The production build talks to port 8100. For this file, send those calls to the AWS-mode backend.
  await page.route("http://localhost:8100/**", (route) =>
    route.continue({ url: route.request().url().replace(":8100/", ":8101/") }),
  );
  await page.goto("/upload", { waitUntil: "networkidle" });
});

async function upload(page: Page) {
  await page.getByLabel("Choose a cooking video").setInputFiles(video);
  await page.getByLabel("Recipe name").fill("Cheeni wala ghee");
  await page.getByLabel("Cook’s name").fill("Kamla");
  await page.getByLabel(/What do you call them/).fill("Nani");
  await page.getByLabel("Language").selectOption("Hinglish");
  await page.getByLabel("Regional cuisine").selectOption("North Indian");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Save and start processing" }).click();
  await expect(page.getByTestId("job-status")).toHaveText("Recipe ready", { timeout: 45_000 });
}

test("the upload page says what will be sent to AWS before anything is uploaded", async ({ page }) => {
  await expect(page.getByText("its audio is sent to Amazon Transcribe and selected frames to Amazon Bedrock")).toBeVisible();
});

test("a video becomes a recipe grounded in that video", async ({ page }) => {
  test.setTimeout(90_000);
  await upload(page);

  for (const stage of ["upload", "prepare", "scenes", "listen", "align", "observe", "generate", "andaaz", "validate"]) {
    await expect(page.getByTestId(`stage-${stage}`)).toContainText("Done");
  }
  await expect(page.getByTestId("extracted-frames").locator("img").first()).toBeVisible();

  await page.getByRole("link", { name: "Open the recipe" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Cheeni wala ghee");
  await expect(page.getByTestId("provenance")).toContainText("AI wrote this recipe from your video");
  await expect(page.getByText("Demo data")).toHaveCount(0);

  const ingredients = page.getByRole("region", { name: "Ingredients" });
  await expect(ingredients.locator("li").filter({ hasText: "Ghee" })).toContainText("दो चम्मच");
  // The model claimed "100 grams". Nobody said that, so it must not be here.
  await expect(ingredients.locator("li").filter({ hasText: "Sugar" })).toContainText("Quantity unknown");
  await expect(page.getByText("100 grams")).toHaveCount(0);

  await expect(page.getByText("अब इतनी चीनी डालो।")).toBeVisible();
  await expect(page.getByText("A blue screen fills the frame.")).toBeVisible();

  // Step timestamps seek the family's own video.
  const player = page.locator('[data-testid="player"] video');
  await expect(player).toHaveAttribute("src", /localhost:8101\/api\/v1\/media\//);
  await page.getByRole("button", { name: "Play step 2 from 00:05" }).click();
  await expect.poll(() => player.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThanOrEqual(5);
  await expect(page.getByText("Illustrat")).toHaveCount(0);
});

test("cooking mode shows frames from the video", async ({ page }) => {
  test.setTimeout(90_000);
  await upload(page);
  await page.getByRole("link", { name: "Open the recipe" }).click();
  await page.getByRole("link", { name: "Start cooking" }).click();

  await expect(page.getByTestId("step-count")).toHaveText("Step 1 of 2");
  const frame = page.getByTestId("video-frame");
  await expect(frame).toBeVisible();
  await expect.poll(() => frame.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  await expect(page.getByText("From your video")).toBeVisible();
  await expect(page.getByText("Illustrative frame")).toHaveCount(0);
});

test("“itni” in the video becomes a moment with its frames and both readings", async ({ page }) => {
  test.setTimeout(90_000);
  await upload(page);
  await page.getByRole("link", { name: "Open the recipe" }).click();
  await page.getByRole("link", { name: /See what AI understood/ }).click();

  await expect(page.getByTestId("col-said")).toContainText("अब इतनी चीनी डालो।");
  await expect(page.getByTestId("col-said")).toContainText("At 00:05 in the video");
  await expect(page.getByTestId("col-did")).toContainText("The scoop is a small steel spoon.");
  await expect(page.getByTestId("col-understood")).toContainText("One heaped scoop from a small steel spoon");

  // The evidence is this recipe's own footage, opened at the moment the phrase was said.
  const player = page.getByTestId("moment-video");
  await expect(player).toHaveAttribute("src", /localhost:8101\/api\/v1\/media\//);
  await expect.poll(() => player.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThanOrEqual(5);
  const frame = page.getByTestId("moment-frame").first();
  await expect.poll(() => frame.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  await expect(page.getByText("Illustrative frames")).toHaveCount(0);
  await expect(page.getByText("Demo data")).toHaveCount(0);

  // The fake model claimed "100 grams" in its explanation. Nobody said that.
  await expect(page.getByTestId("measurement-guard")).toContainText("It was removed");
  await expect(page.getByText("100 grams")).toHaveCount(0);

  await page.getByRole("button", { name: /Words only/ }).click();
  await expect(page.getByTestId("col-understood")).toContainText("the words don't say which");

  await page.getByRole("button", { name: /Words \+ video/ }).click();
  await page.getByRole("button", { name: "Enter the measurement" }).click();
  await page.getByLabel("Amount", { exact: true }).fill("3");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("decision")).toContainText("3 spoons");
});
