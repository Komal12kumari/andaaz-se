import { expect, type Page, test } from "@playwright/test";

const halwa = "/recipes/gajar-ka-halwa";

/** Wait for React to attach and the first API responses to land before clicking things. */
async function open(page: Page, path: string) {
  await page.goto(path, { waitUntil: "networkidle" });
}

test.describe("see what AI understood", () => {
  test.beforeEach(async ({ page }) => {
    await open(page, `${halwa}/understood`);
  });

  test("shows speech, evidence and interpretation for the first instruction", async ({ page }) => {
    const panel = page.getByTestId("understanding");
    await expect(panel).toContainText("थोड़ा सा घी डाल दो");
    await expect(panel).toContainText("Add a little ghee");
    await expect(panel).toContainText("One heaped scoop is added");
    await expect(panel).toContainText("One heaped scoop from a small steel spoon");
    await expect(panel).toContainText("Medium confidence", { ignoreCase: true });
  });

  test("the evidence window scrubs and plays", async ({ page }) => {
    await expect(page.getByTestId("evidence-time")).toHaveText("00:42");
    await page.getByRole("slider", { name: "Scrub through the evidence window" }).fill("45");
    await expect(page.getByTestId("evidence-time")).toHaveText("00:45");
    await page.getByRole("button", { name: /Before/ }).click();
    await expect(page.getByTestId("evidence-time")).toHaveText("00:39");
    await page.getByRole("button", { name: "Play evidence window" }).click();
    await expect(page.getByTestId("evidence-time")).not.toHaveText("00:39");
  });

  test("confirming persists and reaches the ingredient list and the assistant", async ({ page }) => {
    await page.getByRole("button", { name: "Yes, that’s right" }).click();
    await expect(page.getByTestId("decision")).toContainText("Confirmed by family");
    await expect(page.getByTestId("review-progress")).toContainText("1 of 5 reviewed");
    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByTestId("decision")).toContainText("One heaped scoop from a small steel spoon");

    await open(page, halwa);
    await expect(page.getByTestId("family-value")).toContainText("One heaped scoop from a small steel spoon");
    await page.getByRole("button", { name: "Ask about this recipe" }).click();
    await page.getByRole("button", { name: "How much ghee should I add?" }).click();
    await expect(page.getByTestId("assistant-messages")).toContainText("your family recorded “One heaped scoop from a small steel spoon”");
  });

  test("shows the four columns side by side, in order", async ({ page }) => {
    const headings = page.getByTestId("understanding").getByRole("heading", { level: 2 });
    await expect(headings).toContainText(["What Dadi said", "What Dadi did", "What AI understood", "What needs confirmation"]);
    const tops = await page.getByTestId("understanding").locator(":scope > section").evaluateAll((els) => els.map((e) => (e as HTMLElement).offsetTop));
    expect(new Set(tops).size).toBe(1);
  });

  test("the same moment reads differently without the video", async ({ page }) => {
    await page.getByRole("button", { name: /Words only/ }).click();
    await expect(page.getByTestId("col-said")).toContainText("थोड़ा सा घी डाल दो");
    await expect(page.getByTestId("col-did")).toContainText("A transcript can’t see");
    await expect(page.getByTestId("col-understood")).toContainText("could be anything from a smear to several spoonfuls");
    await expect(page.getByTestId("col-understood")).not.toContainText("One heaped scoop");
    await expect(page.getByRole("button", { name: "Yes, that’s right" })).toHaveCount(0);

    await page.getByRole("button", { name: /Words \+ video/ }).click();
    await expect(page.getByTestId("col-did")).toContainText("A small steel spoon is visible");
    await expect(page.getByTestId("col-understood")).toContainText("One heaped scoop from a small steel spoon");
  });

  test("a visual cue is answered by what was shown", async ({ page }) => {
    await page.getByRole("button", { name: /Carrot colour/ }).click();
    await expect(page.getByTestId("col-said")).toContainText("ऐसा हो जाए");
    await expect(page.getByTestId("col-understood")).toContainText("Darker, glossy red and limp");
    await page.getByRole("button", { name: "Describe it myself" }).click();
    await page.getByLabel("How does your family know it’s ready?").fill("When the raw smell goes");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByTestId("decision")).toContainText("When the raw smell goes");
  });

  test("a measurement is edited as an amount and a unit", async ({ page }) => {
    await page.getByRole("button", { name: "Enter the measurement" }).click();
    await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
    await page.getByLabel("Amount", { exact: true }).fill("2");
    await page.getByLabel("Unit").selectOption("tablespoons");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByTestId("decision")).toContainText("2 tablespoons");
    await open(page, halwa);
    await expect(page.getByTestId("family-value")).toContainText("2 tablespoons");
  });

  test("an unknown quantity can be supplied by the family, and undone", async ({ page }) => {
    await page.getByRole("button", { name: /^3\s*Milk/ }).click();
    await expect(page.getByTestId("understanding")).toContainText("No estimate given");
    await expect(page.getByRole("button", { name: "Yes, that’s right" })).toHaveCount(0);
    await page.getByRole("button", { name: "Enter the measurement" }).click();
    await page.getByRole("button", { name: "In your words" }).click();
    await page.getByLabel("In your family’s words").fill("about 1 litre");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByTestId("decision")).toContainText("Corrected by family");
    await page.getByRole("button", { name: "Change this" }).click();
    await expect(page.getByTestId("decision")).toHaveCount(0);
  });

  test("one confirmation can apply to two ingredients", async ({ page }) => {
    await page.getByRole("button", { name: /Cashews and almonds/ }).click();
    await page.getByRole("button", { name: "Yes, that’s right" }).click();
    await expect(page.getByTestId("decision")).toContainText("Confirmed by family");
    await open(page, halwa);
    await expect(page.getByTestId("family-value")).toHaveCount(2);
  });

  test("leaving it to andaaz adds no quantity", async ({ page }) => {
    await page.getByRole("button", { name: "Nobody knows. It’s andaaz" }).click();
    await expect(page.getByTestId("decision")).toContainText("Cook it by feel");
    await open(page, halwa);
    await expect(page.getByTestId("family-value")).toHaveCount(0);
  });
});

test.describe("recipe details", () => {
  test.beforeEach(async ({ page }) => {
    await open(page, halwa);
  });

  test("a step timestamp plays the storyboard from that moment", async ({ page }) => {
    await page.getByRole("button", { name: "Play step 5 from 08:08" }).click();
    await expect(page.getByTestId("player-time")).toHaveText(/08:(0[89]|[1-5]\d)/);
    await expect(page.getByRole("button", { name: "Pause storyboard" })).toBeVisible();
  });

  test("a step timestamp seeks a real attached video", async ({ page }) => {
    await open(page, "/recipes/masala-chai");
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
      await new Promise((r) => setTimeout(r, 7000));
      await new Promise((r) => { rec.onstop = r; rec.stop(); });
      window.clearInterval(paint);
      const bytes = new Uint8Array(await new Blob(chunks).arrayBuffer());
      let s = "";
      for (const b of bytes) s += String.fromCharCode(b);
      return btoa(s);
    });
    await page.getByTestId("player-file").setInputFiles({ name: "chai.webm", mimeType: "video/webm", buffer: Buffer.from(base64, "base64") });
    const video = page.locator('[data-testid="player"] video');
    await expect(video).toBeVisible();
    await page.getByRole("button", { name: "Play step 1 from 00:04" }).click();
    await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThanOrEqual(4);
    await page.getByRole("button", { name: "Remove video" }).click();
    await expect(video).toHaveCount(0);
  });

  test("ingredient checklist persists and clears", async ({ page }) => {
    await page.getByText("Red carrots", { exact: true }).click();
    await expect(page.getByTestId("checked-count")).toHaveText("1 of 7 ready");
    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByTestId("checked-count")).toHaveText("1 of 7 ready");
    await page.getByRole("button", { name: "Clear checklist" }).click();
    await expect(page.getByTestId("checked-count")).toHaveText("0 of 7 ready");
  });

  test("checkpoints enlarge and replay", async ({ page }) => {
    await page.getByRole("button", { name: "Enlarge checkpoint for step 3" }).click();
    await expect(page.getByRole("dialog")).toContainText("Darker red, glossy, and limp");
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Replay this moment" }).first().click();
    await expect(page.getByRole("dialog")).toContainText("00:08 to 00:34");
  });

  test("edits are validated and persist", async ({ page }) => {
    await page.getByRole("button", { name: "Edit" }).click();
    const name = page.getByLabel("Recipe name");
    await name.fill("");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "Give the recipe a name" })).toBeVisible();
    await name.fill("Dadi’s Halwa");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.reload({ waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Dadi’s Halwa");
  });

  test("delete moves to the vault bin, and restore brings it back", async ({ page }) => {
    await page.getByRole("button", { name: "Delete" }).click();
    await page.getByRole("button", { name: "Delete recipe" }).click();
    await expect(page).toHaveURL(/\/vault$/);
    await expect(page.getByTestId("recipe-card")).toHaveCount(5);
    await page.getByRole("tab", { name: /Recently deleted/ }).click();
    await page.getByRole("button", { name: "Restore" }).click();
    await page.getByRole("tab", { name: "All recipes" }).click();
    await expect(page.getByTestId("recipe-card")).toHaveCount(6);
  });

  test("share is visibly unavailable", async ({ page }) => {
    const share = page.getByRole("button", { name: /Share/ });
    await expect(share).toBeDisabled();
    await expect(share).toContainText("Phase 8");
  });

  test("favourite toggles", async ({ page }) => {
    await page.getByRole("button", { name: "Favourite" }).click();
    await expect(page.getByRole("button", { name: "Favourited" })).toBeVisible();
  });
});

test.describe("assistant", () => {
  test.beforeEach(async ({ page }) => {
    await open(page, halwa);
    await page.getByRole("button", { name: "Ask about this recipe" }).click();
  });

  test("says it is not an AI model", async ({ page }) => {
    await expect(page.getByRole("dialog")).toContainText("No AI model is connected, because AI processing is switched off");
  });

  test("does not invent a milk quantity", async ({ page }) => {
    await page.getByLabel("Your question").fill("how much doodh?");
    await page.getByRole("button", { name: "Send question" }).click();
    await expect(page.getByTestId("assistant-messages")).toContainText("doesn’t establish a quantity");
  });

  test("admits when the recipe does not cover a question", async ({ page }) => {
    await page.getByRole("button", { name: "Can I make it in a pressure cooker?" }).click();
    await expect(page.getByTestId("assistant-messages")).toContainText("I won’t make something up");
  });

  test("cites a step and replays it", async ({ page }) => {
    await page.getByLabel("Your question").fill("cardamom");
    await page.getByRole("button", { name: "Send question" }).click();
    await page.getByRole("button", { name: /Step 6 at/ }).click();
    await expect(page.getByTestId("player").last()).toBeVisible();
    await expect(page.getByRole("dialog").filter({ hasText: "Replaying this part" })).toContainText("10:41 to 11:42");
  });
});

test.describe("guided cooking", () => {
  test("steps forward and back, by button and keyboard", async ({ page }) => {
    await open(page, `${halwa}/cook`);
    await expect(page.getByTestId("step-count")).toHaveText("Step 1 of 7");
    await expect(page.getByRole("button", { name: "Previous" })).toBeDisabled();
    await page.getByRole("button", { name: "Next step" }).click();
    await expect(page.getByTestId("step-count")).toHaveText("Step 2 of 7");
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("step-count")).toHaveText("Step 3 of 7");
    await page.keyboard.press("ArrowLeft");
    await expect(page.getByTestId("step-count")).toHaveText("Step 2 of 7");
  });

  test("changing step swaps the instruction and its timer", async ({ page }) => {
    await open(page, "/recipes/masala-chai/cook");
    await expect(page.getByTestId("step-instruction")).toHaveText("Boil the water with crushed ginger.");
    await expect(page.getByRole("timer")).toHaveText("03:00");
    await page.getByRole("button", { name: "Start timer" }).click();
    await page.getByRole("button", { name: "Next step" }).click();
    await expect(page.getByTestId("step-instruction")).toHaveText("Add tea leaves, sugar and milk, and let it rise three times.");
    await expect(page.getByRole("timer")).toHaveText("06:00");
    await page.waitForTimeout(1500);
    await page.getByRole("button", { name: "Previous" }).click();
    await expect(page.getByTestId("step-instruction")).toHaveText("Boil the water with crushed ginger.");
    await expect(page.getByRole("timer")).toHaveText(/02:5\d/);
  });

  test("timer counts down, finishes and resets", async ({ page }) => {
    await page.clock.install();
    await open(page, "/recipes/masala-chai/cook");
    const timer = page.getByRole("timer");
    await expect(timer).toHaveText("03:00");
    await page.getByRole("button", { name: "Start timer" }).click();
    await page.clock.fastForward(61_000);
    await expect(timer).toHaveText(/01:5\d/);
    await page.clock.fastForward(130_000);
    await expect(page.getByText("Time’s up. Check the pan.")).toBeVisible();
    await page.getByRole("button", { name: "Reset timer" }).click();
    await expect(timer).toHaveText("03:00");
  });

  test("finishes and can start again", async ({ page }) => {
    await open(page, "/recipes/masala-chai/cook");
    await page.getByRole("button", { name: "Next step" }).click();
    await page.getByRole("button", { name: "Finish" }).click();
    await expect(page.getByRole("heading", { name: "Ban gaya." })).toBeVisible();
    await page.getByRole("button", { name: "Cook it again" }).click();
    await expect(page.getByTestId("step-count")).toHaveText("Step 1 of 2");
  });

  test("ingredients, replay and ask all open", async ({ page }) => {
    await open(page, `${halwa}/cook`);
    await page.getByRole("button", { name: "Ingredients" }).click();
    await expect(page.getByRole("dialog")).toContainText("Red carrots");
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Replay the original instruction" }).click();
    await expect(page.getByRole("dialog").getByTestId("player")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Ask" }).click();
    await expect(page.getByRole("dialog")).toContainText("Ask about this recipe");
  });

  test("pan photo previews locally and a sample says why it can’t be compared", async ({ page }) => {
    await open(page, `${halwa}/cook`);
    await page.getByRole("button", { name: "Check my pan" }).click();
    const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");
    await page.getByTestId("compare-file").setInputFiles({ name: "pan.png", mimeType: "image/png", buffer: png });
    await expect(page.getByAltText("Your cooking right now")).toBeVisible();
    await expect(page.getByRole("button", { name: "Compare with the video" })).toBeDisabled();
    await expect(page.getByTestId("compare-unavailable")).toContainText("This sample has no video to compare with");
  });

  test("voice guidance toggles", async ({ page }) => {
    await open(page, `${halwa}/cook`);
    await page.getByRole("button", { name: "Voice off" }).click();
    await expect(page.getByRole("button", { name: "Voice on" })).toBeVisible();
  });
});

test.describe("upload", () => {
  test.beforeEach(async ({ page }) => {
    await open(page, "/upload");
  });

  test("reports every missing field", async ({ page }) => {
    await page.getByRole("button", { name: "Save and start processing" }).click();
    for (const message of ["Add the cooking video first.", "What is this dish called?", "Who is cooking?", "Choose the language they speak in the video", "Choose a regional cuisine", "Please confirm you have their permission"]) {
      await expect(page.getByText(message)).toBeVisible();
    }
  });

  test("rejects a file that is not a video", async ({ page }) => {
    await page.getByLabel("Choose a cooking video").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("hello") });
    await expect(page.getByText("That file type isn’t supported.")).toBeVisible();
  });

  test("an incomplete form sends nothing to the server", async ({ page }) => {
    const writes: string[] = [];
    page.on("request", (r) => { if (r.method() !== "GET") writes.push(r.url()); });
    await page.getByLabel("Choose a cooking video").setInputFiles({ name: "halwa.mp4", mimeType: "video/mp4", buffer: Buffer.alloc(4096) });
    await expect(page.getByTestId("video-size")).toHaveText("4 KB");
    await page.getByRole("button", { name: "Save and start processing" }).click();
    await expect(page.getByText("What is this dish called?")).toBeVisible();
    expect(writes).toEqual([]);
  });

  test("a chosen video can be removed", async ({ page }) => {
    await page.getByLabel("Choose a cooking video").setInputFiles({ name: "halwa.mov", mimeType: "video/quicktime", buffer: Buffer.alloc(2048) });
    await page.getByRole("button", { name: "Remove" }).click();
    await expect(page.getByText("Drop the cooking video here")).toBeVisible();
  });
});

test.describe("camera", () => {
  test.use({
    permissions: ["camera", "microphone"],
  });

  test("records a video and shows it in the preview", async ({ page }) => {
    await open(page, "/upload");
    await page.getByRole("button", { name: "Record with this device’s camera" }).click();
    await page.getByRole("button", { name: "Start recording" }).click();
    await page.waitForTimeout(2200);
    await page.getByRole("button", { name: "Stop recording" }).click();
    await expect(page.getByTestId("video-preview")).toContainText(/recording\.(webm|mp4)/);
    await expect(page.getByTestId("video-duration")).toHaveText(/00:0\d/);
  });
});

test.describe("processing preview", () => {
  test.beforeEach(async ({ page }) => {
    await page.clock.install();
    await open(page, "/processing");
  });

  async function advance(page: Page, times: number) {
    for (let i = 0; i < times; i++) {
      await page.clock.runFor(1000);
      await page.waitForTimeout(60);
    }
  }

  test("is labelled as a preview and completes", async ({ page }) => {
    await expect(page.getByText("No video is being uploaded or processed.")).toBeVisible();
    await page.getByRole("button", { name: "Play the walkthrough" }).click();
    await advance(page, 10);
    await expect(page.getByTestId("job-status")).toHaveText("Walkthrough complete");
  });

  test("fails on request and recovers with retry", async ({ page }) => {
    await page.getByLabel(/Include an example failure/).check();
    await page.getByRole("button", { name: "Play the walkthrough" }).click();
    await advance(page, 6);
    await expect(page.getByTestId("job-status")).toHaveText("Walkthrough paused on an example error");
    await page.getByRole("button", { name: "Retry this stage" }).click();
    await advance(page, 8);
    await expect(page.getByTestId("job-status")).toHaveText("Walkthrough complete");
  });
});

test.describe("family vault", () => {
  test.beforeEach(async ({ page }) => {
    await open(page, "/vault");
  });

  test("searches by ingredient", async ({ page }) => {
    await page.getByRole("searchbox").fill("saffron");
    await expect(page.getByTestId("recipe-card")).toHaveCount(1);
  });

  test("a family member opens their recipes", async ({ page }) => {
    await page.getByRole("tab", { name: "Family members" }).click();
    await page.getByRole("button", { name: /Nani/ }).click();
    await expect(page.getByTestId("recipe-card")).toHaveCount(2);
    await page.getByRole("button", { name: "Show everyone" }).click();
    await expect(page.getByTestId("recipe-card")).toHaveCount(6);
  });

  test("collections can be created, filled, persisted and deleted", async ({ page }) => {
    await page.getByRole("tab", { name: "Collections" }).click();
    await page.getByLabel("New collection name").fill("Diwali at Nani’s");
    await page.getByRole("button", { name: "Create" }).click();
    await page.getByRole("button", { name: "Choose recipes" }).click();
    await page.getByLabel("Masala Chai").click();
    await expect(page.getByLabel("Masala Chai")).toBeChecked();
    await page.getByRole("button", { name: "Done" }).click();
    await page.reload({ waitUntil: "networkidle" });
    await page.getByRole("tab", { name: "Collections" }).click();
    await expect(page.getByTestId("collection")).toContainText("1 recipe");
    await page.getByRole("button", { name: "Delete collection Diwali at Nani’s" }).click();
    await page.getByRole("button", { name: "Delete collection", exact: true }).click();
    await expect(page.getByTestId("collection")).toHaveCount(0);
  });

  test("favourites tab reflects the heart", async ({ page }) => {
    await page.getByRole("button", { name: "Add Masala Chai to favourites" }).click();
    await page.getByRole("tab", { name: "Favourites" }).click();
    await expect(page.getByTestId("recipe-card")).toHaveCount(1);
  });
});

test.describe("authentication screens", () => {
  test("sign up validates, then says accounts are unavailable", async ({ page }) => {
    await open(page, "/sign-up");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("Enter a valid email address")).toBeVisible();
    await page.getByLabel("Your name").fill("Asha");
    await page.getByLabel("Email").fill("asha@example.com");
    await page.getByLabel("Password", { exact: true }).fill("long-enough");
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("nothing you typed was sent or saved")).toBeVisible();
  });

  test("password visibility toggles", async ({ page }) => {
    await open(page, "/sign-in");
    await page.getByRole("button", { name: "Show password" }).click();
    await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
  });

  test("forgot password and back", async ({ page }) => {
    await open(page, "/sign-in");
    await page.getByRole("link", { name: "Forgot password?" }).click();
    await expect(page.getByRole("heading", { name: "Forgot your password?" })).toBeVisible();
    await page.getByRole("link", { name: "Back to sign in" }).click();
    await expect(page).toHaveURL(/\/sign-in$/);
  });

  test("demo mode goes to the cookbook", async ({ page }) => {
    await open(page, "/sign-in");
    await page.getByRole("link", { name: "Continue in demo mode" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);
  });
});

const routes = [
  "/", "/dashboard", "/vault", "/upload", "/processing", "/credits",
  "/sign-in", "/sign-up", "/forgot-password",
  halwa, `${halwa}/understood`, `${halwa}/cook`,
];

for (const [name, viewport] of [["desktop", { width: 1280, height: 860 }], ["mobile", { width: 390, height: 844 }]] as const) {
  test.describe(`every route on ${name}`, () => {
    test.use({ viewport });
    for (const path of routes) {
      test(`${path} renders without errors or horizontal overflow`, async ({ page }) => {
        const errors: string[] = [];
        page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
        page.on("pageerror", (e) => errors.push(String(e)));
        await open(page, path);
        await expect(page.locator("h1")).toBeVisible();
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(overflow).toBeLessThanOrEqual(0);
        expect(errors).toEqual([]);
      });
    }
  });
}
