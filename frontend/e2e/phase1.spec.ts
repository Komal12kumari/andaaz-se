import { expect, test } from "@playwright/test";

test.describe("landing page", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
  });

  test("shows the hero and routes both calls to action", async ({ page }) => {
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Some recipes were never written down.");
    await page.getByRole("link", { name: "Explore a Sample Recipe" }).click();
    await expect(page).toHaveURL(/\/recipes\/gajar-ka-halwa$/);
  });

  test("every in-page nav link has a target", async ({ page }) => {
    for (const id of ["how-it-works", "recipes", "our-story"]) {
      await expect(page.locator(`#${id}`)).toHaveCount(1);
    }
  });

  test("interpretation example switches, and shows no estimate for milk", async ({ page }) => {
    const result = page.getByTestId("andaaz-result");
    await expect(result).toContainText("One heaped scoop from a small steel spoon");
    await page.getByRole("button", { name: "Milk", exact: true }).click();
    await expect(result).toContainText("No estimate given");
    await expect(result).toContainText("Low confidence", { ignoreCase: true });
  });
});

test.describe("mobile", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("menu opens and leads to sign in", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Open menu" }).click();
    await page.getByRole("navigation", { name: "Mobile" }).getByRole("link", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/sign-in$/);
  });

  for (const path of ["/", "/dashboard", "/recipes/gajar-ka-halwa", "/upload"]) {
    test(`no horizontal overflow on ${path}`, async ({ page }) => {
      await page.goto(path);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow).toBeLessThanOrEqual(0);
    });
  }
});

test.describe("dashboard", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/dashboard");
  });

  test("lists all six samples and searches by ingredient", async ({ page }) => {
    await expect(page.getByTestId("recipe-card")).toHaveCount(6);
    await page.getByRole("searchbox").fill("cardamom");
    await expect(page.getByTestId("recipe-card")).toHaveCount(1);
    await page.getByRole("searchbox").fill("pizza");
    await expect(page.getByText("Nothing on this shelf")).toBeVisible();
  });

  test("filters by cuisine and family member", async ({ page }) => {
    await page.getByLabel("Filter by cuisine").selectOption("Punjabi");
    await expect(page.getByTestId("recipe-card")).toHaveCount(2);
    await page.getByRole("button", { name: "Clear" }).click();
    await page.getByLabel("Filter by family member").selectOption("Savitri Devi");
    await expect(page.getByTestId("recipe-card")).toHaveCount(2);
  });

  test("family collection applies its filter", async ({ page }) => {
    await page.getByRole("button", { name: /Nana’s kitchen/ }).click();
    await expect(page.getByTestId("recipe-card")).toHaveCount(1);
    await expect(page.getByRole("link", { name: "Masala Chai" })).toBeVisible();
  });

  test("favourites persist across a reload", async ({ page }) => {
    // Wait for hydration before interacting.
    await expect(page.getByTestId("backend-status")).toContainText("online");
    await page.getByRole("button", { name: "Add Masala Chai to favourites" }).click();
    await expect(page.getByRole("button", { name: "Favourites (1)" })).toBeVisible();
    await page.reload();
    await page.getByRole("button", { name: "Favourites (1)" }).click();
    await expect(page.getByTestId("recipe-card")).toHaveCount(1);
  });

  test("reaches the FastAPI health endpoint", async ({ page }) => {
    await expect(page.getByTestId("backend-status")).toContainText("Backend online · demo mode");
  });

  test("says so when the backend is down", async ({ page }) => {
    await page.route("**/api/v1/health", (route) => route.abort());
    await page.reload();
    await expect(page.getByTestId("backend-status")).toContainText("Backend unreachable");
  });
});

test.describe("routes", () => {
  for (const id of ["gajar-ka-halwa", "sarson-ka-saag", "makki-ki-roti", "moong-dal-halwa", "gond-ke-laddu", "masala-chai"]) {
    test(`renders sample recipe ${id}`, async ({ page }) => {
      const response = await page.goto(`/recipes/${id}`);
      expect(response?.status()).toBe(200);
      await expect(page.getByRole("heading", { name: "Method" })).toBeVisible();
      await expect(page.getByText("Demo data")).toBeVisible();
    });
  }

  test("unknown paths get the 404 page", async ({ page }) => {
    const response = await page.goto("/nope");
    expect(response?.status()).toBe(404);
    await expect(page.getByRole("heading", { name: "This page was never written down" })).toBeVisible();
  });
});
