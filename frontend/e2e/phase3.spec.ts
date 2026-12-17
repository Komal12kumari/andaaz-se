import { expect, type Page, test } from "@playwright/test";
import { readdirSync, renameSync } from "node:fs";
import path from "node:path";

// Matches DATA_DIR in playwright.config.ts.
const media = path.resolve(__dirname, "../../backend/.data-e2e/media");
const api = "http://localhost:8100/api/v1";

/** Records a short, real WebM in the browser, so the backend receives and serves actual video. */
async function makeVideo(page: Page): Promise<Buffer> {
  const base64 = await page.evaluate(async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 64;
    canvas.height = 64;
    const ctx = canvas.getContext("2d")!;
    let n = 0;
    const paint = window.setInterval(() => {
      ctx.fillStyle = n++ % 2 ? "#c65d3b" : "#702e2e";
      ctx.fillRect(0, 0, 64, 64);
    }, 50);
    const rec = new MediaRecorder(canvas.captureStream(20), { mimeType: "video/webm" });
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.start(200);
    await new Promise((r) => setTimeout(r, 1500));
    await new Promise((r) => { rec.onstop = r; rec.stop(); });
    window.clearInterval(paint);
    const bytes = new Uint8Array(await new Blob(chunks).arrayBuffer());
    let s = "";
    for (const b of bytes) s += String.fromCharCode(b);
    return btoa(s);
  });
  return Buffer.from(base64, "base64");
}

async function fillForm(page: Page, buffer: Buffer) {
  await page.getByLabel("Choose a cooking video").setInputFiles({ name: "kheer.webm", mimeType: "video/webm", buffer });
  await page.getByLabel("Recipe name").fill("Nani ki kheer");
  await page.getByLabel("Cook’s name").fill("Kamla");
  await page.getByLabel(/What do you call them/).fill("Nani");
  await page.getByLabel("Language").selectOption("Hinglish");
  await page.getByLabel("Regional cuisine").selectOption("North Indian");
  await page.getByRole("checkbox").check();
}

const submit = (page: Page) => page.getByRole("button", { name: "Save and start processing" }).click();
const blocked = "Video processed up to the AI steps";

test.beforeEach(async ({ page }) => {
  await page.goto("/upload", { waitUntil: "networkidle" });
});

test("the complete journey: upload, process, watch, edit, delete, restore, delete forever", async ({ page }) => {
  await fillForm(page, await makeVideo(page));
  await submit(page);

  // A real job: the upload is verified, and nothing that hasn't been built claims to have run.
  await expect(page).toHaveURL(/\/jobs\/[\w-]+$/);
  const jobUrl = page.url();
  await expect(page.getByTestId("job-status")).toHaveText(blocked);
  for (const stage of ["upload", "prepare", "scenes"]) {
    await expect(page.getByTestId(`stage-${stage}`)).toContainText("Done");
  }
  await expect(page.getByTestId("stage-listen")).toContainText("Waiting for AI processing");
  for (const stage of ["align", "observe", "generate", "validate"]) {
    await expect(page.getByTestId(`stage-${stage}`)).toContainText("Not started");
  }
  await expect(page.getByTestId("extracted-frames").locator("img").first()).toBeVisible();
  await expect(page.getByText("AI processing is switched off on this server")).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with AI processing" })).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId("job-status")).toHaveText(blocked);

  // It appears on the dashboard, both as a recipe and as a job.
  await page.goto("/dashboard");
  await expect(page.getByTestId("recipe-card")).toHaveCount(7);
  await expect(page.getByTestId("job-list")).toContainText("Nani ki kheer");
  await page.getByTestId("job-list").getByRole("link").click();
  await expect(page).toHaveURL(jobUrl);

  // The stored video comes back through a signed URL and plays.
  await page.getByRole("link", { name: "Watch the saved video" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Nani ki kheer");
  await expect(page.getByText("As made by Nani, Kamla")).toBeVisible();
  const video = page.getByTestId("stored-video");
  await expect(video).toHaveAttribute("src", /\/api\/v1\/media\/[0-9a-f]+\?expires=\d+&signature=/);
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.readyState)).toBeGreaterThan(0);
  await video.evaluate((v: HTMLVideoElement) => { v.muted = true; return v.play(); });
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThan(0);
  const src = (await video.getAttribute("src"))!;

  // Edits are saved on the server.
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Recipe name").fill("Nani’s Diwali kheer");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Nani’s Diwali kheer");

  // There is no recipe to cook from yet.
  const recipeUrl = page.url();
  await page.goto(`${recipeUrl}/cook`);
  await expect(page.getByRole("heading", { name: "This recipe hasn’t been written yet" })).toBeVisible();

  // Delete and restore.
  await page.goto(recipeUrl);
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete recipe" }).click();
  await expect(page).toHaveURL(/\/vault$/);
  await expect(page.getByTestId("recipe-card")).toHaveCount(6);
  await page.getByRole("tab", { name: /Recently deleted/ }).click();
  await page.getByRole("button", { name: "Restore" }).click();
  await page.getByRole("tab", { name: "All recipes" }).click();
  await expect(page.getByTestId("recipe-card")).toHaveCount(7);

  // Delete forever takes the video with it, including through a link issued earlier.
  expect((await page.request.get(src)).status()).toBe(200);
  await page.goto(recipeUrl);
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete recipe" }).click();
  await page.getByRole("tab", { name: /Recently deleted/ }).click();
  await page.getByRole("button", { name: "Delete forever" }).click();
  await expect(page.getByRole("dialog")).toContainText("its original video");
  await page.getByRole("dialog").getByRole("button", { name: "Delete forever" }).click();
  await expect(page.getByText("Nothing deleted")).toBeVisible();
  expect((await page.request.get(src)).status()).toBe(404);
  await page.goto(recipeUrl);
  await expect(page.getByRole("heading", { name: "This page was never written down" })).toBeVisible();
  await page.goto(jobUrl);
  await expect(page.getByRole("heading", { name: "This page was never written down" })).toBeVisible();
});

test("a file that only pretends to be a video is refused by the server", async ({ page }) => {
  await fillForm(page, Buffer.from("this is not a webm file at all"));
  await submit(page);
  await expect(page.getByText("doesn’t look like an MP4, MOV or WebM video")).toBeVisible();
  await expect(page).toHaveURL(/\/upload$/);
});

test("an upload in flight can be cancelled, keeping the form", async ({ page }) => {
  await page.route(`${api}/media/**`, () => {
    // Never answered: the upload hangs until the user cancels it.
  });
  await fillForm(page, await makeVideo(page));
  await submit(page);
  await page.getByRole("button", { name: "Cancel upload" }).click();
  await expect(page.getByTestId("upload-progress")).toHaveCount(0);
  await expect(page.getByLabel("Recipe name")).toHaveValue("Nani ki kheer");
  await page.unrouteAll({ behavior: "ignoreErrors" });
  await submit(page);
  await expect(page.getByTestId("job-status")).toHaveText(blocked);
});

test("a failure after the upload is retried without uploading or creating anything twice", async ({ page }) => {
  let uploads = 0;
  page.on("request", (r) => { if (r.method() === "PUT" && r.url().includes("/media/")) uploads++; });
  await page.route(`${api}/jobs`, (route) => (route.request().method() === "POST" ? route.abort() : route.continue()));
  await fillForm(page, await makeVideo(page));
  await submit(page);
  await expect(page.getByText("Can’t reach the Virasat server")).toBeVisible();

  await page.unroute(`${api}/jobs`);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByTestId("job-status")).toHaveText(blocked);
  expect(uploads).toBe(1);
  await page.goto("/dashboard");
  await expect(page.getByTestId("recipe-card")).toHaveCount(7);
  await expect(page.getByTestId("job-list").getByRole("listitem")).toHaveCount(1);
});

test("a job that fails shows the reason and can be retried", async ({ page }) => {
  // Hold back job creation until the stored file has been moved out of the way.
  await page.route(`${api}/jobs`, (route) => (route.request().method() === "POST" ? route.abort() : route.continue()));
  const before = new Set(readdirSync(media));
  await fillForm(page, await makeVideo(page));
  await submit(page);
  await expect(page.getByText("Can’t reach the Virasat server")).toBeVisible();
  const added = readdirSync(media).filter((name) => !before.has(name));
  expect(added).toHaveLength(1);
  const file = path.join(media, added[0]);
  renameSync(file, `${file}.away`);

  await page.unroute(`${api}/jobs`);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByTestId("job-status")).toHaveText("Stopped with an error");
  await expect(page.getByTestId("stage-upload")).toContainText("Failed");

  renameSync(`${file}.away`, file);
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByTestId("job-status")).toHaveText(blocked);
});

test("a server outage is shown as an outage, not as sample data, and recovers", async ({ page }) => {
  await page.route(`${api}/**`, (route) => route.abort());
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "We couldn’t load this" })).toBeVisible();
  await expect(page.getByTestId("recipe-card")).toHaveCount(0);
  await page.unroute(`${api}/**`);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByTestId("recipe-card")).toHaveCount(6);
});

test("a change that does not save says so", async ({ page }) => {
  await page.goto("/recipes/gajar-ka-halwa/understood");
  await expect(page.getByTestId("understanding")).toBeVisible();
  await page.route(`${api}/recipes/*/confirm-measurement`, (route) => route.abort());
  await page.getByRole("button", { name: "Yes, that’s right" }).click();
  await expect(page.getByText("That didn’t save.")).toBeVisible();
  await expect(page.getByTestId("decision")).toHaveCount(0);
});

test("a session the server no longer recognises is replaced", async ({ page }) => {
  await page.evaluate(() => localStorage.setItem("virasat-session", "stale-token"));
  await page.goto("/dashboard");
  await expect(page.getByTestId("recipe-card")).toHaveCount(6);
  expect(await page.evaluate(() => localStorage.getItem("virasat-session"))).not.toBe("stale-token");
});

test("another browser cannot see this one’s recipes", async ({ page, browser }) => {
  await fillForm(page, await makeVideo(page));
  await submit(page);
  await expect(page.getByTestId("job-status")).toHaveText(blocked);
  const jobPath = new URL(page.url()).pathname;

  const other = await browser.newContext();
  const stranger = await other.newPage();
  await stranger.goto(jobPath);
  await expect(stranger.getByRole("heading", { name: "This page was never written down" })).toBeVisible();
  await stranger.goto("/dashboard");
  await expect(stranger.getByTestId("recipe-card")).toHaveCount(6);
  await other.close();
});
