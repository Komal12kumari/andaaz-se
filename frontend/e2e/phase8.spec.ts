/**
 * Accounts. The browser is pointed at the backend on 8102, which runs AUTH_BACKEND=cognito against the fake
 * user pool in backend/tests/fake_aws.py. That pool "emails" the code 123456 every time.
 */
import { expect, type Page, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("http://localhost:8100/**", (route) =>
    route.continue({ url: route.request().url().replace(":8100/", ":8102/") }),
  );
});

let n = 0;
const address = (name: string) => `${name}-${Date.now()}-${++n}@example.com`;
const password = "Gajar-halwa-9";

async function signUp(page: Page, email: string) {
  await page.goto("/sign-up", { waitUntil: "networkidle" });
  await page.getByLabel("Your name").fill("Mausi");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Code from the email").fill("123456");
  await page.getByRole("button", { name: "Confirm email" }).click();
  await expect(page.getByText("Your email address is confirmed.")).toBeVisible();
}

async function signIn(page: Page, email: string, secret = password) {
  await page.goto("/sign-in", { waitUntil: "networkidle" });
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(secret);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("the cookbook is closed until you sign in", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/sign-in$/);
  await expect(page.getByRole("link", { name: "Continue in demo mode" })).toHaveCount(0);
});

test("sign up, confirm, sign in, sign out", async ({ page }) => {
  const email = address("mausi");
  await signUp(page, email);
  await signIn(page, email);

  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByText("Your family’s private cookbook.")).toBeVisible();
  const token = await page.evaluate(() => localStorage.getItem("virasat-session"));
  expect(token).toBeTruthy();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  expect(await page.evaluate(() => localStorage.getItem("virasat-session"))).toBeNull();

  // The token is dead on the server too, not just forgotten by this browser.
  const replay = await page.request.get("http://localhost:8102/api/v1/recipes", { headers: { Authorization: `Bearer ${token}` } });
  expect(replay.status()).toBe(401);
});

test("a wrong password says so and keeps you on the page", async ({ page }) => {
  const email = address("chachi");
  await signUp(page, email);
  await signIn(page, email, "not-the-password");
  await expect(page.getByText("That email and password don’t match.")).toBeVisible();
  await expect(page).toHaveURL(/\/sign-in$/);
});

test("a forgotten password can be reset with the emailed code", async ({ page }) => {
  const email = address("bua");
  await signUp(page, email);

  await page.goto("/forgot-password", { waitUntil: "networkidle" });
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send reset code" }).click();
  await page.getByLabel("Code from the email").fill("000000");
  await page.getByLabel("New password", { exact: true }).fill("Kesar-pista-3");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByText("That code is wrong or has expired.")).toBeVisible();

  await page.getByLabel("Code from the email").fill("123456");
  await page.getByRole("button", { name: "Save new password" }).click();
  await expect(page.getByText("Your new password is saved.")).toBeVisible();

  await signIn(page, email, "Kesar-pista-3");
  await expect(page).toHaveURL(/\/dashboard$/);
});
