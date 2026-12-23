import { test, expect } from "@playwright/test";

const pdf = (text: string) =>
  Buffer.from(
    `%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]>>endobj\n%${text}\ntrailer<</Root 1 0 R>>`
  );

test("create a job, correct what was read, and see which files were refused", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel(/Email Address/i).fill(process.env.E2E_EMAIL!);
  await page.getByLabel(/Password/i).fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Requisitions", level: 1 })).toBeVisible();

  await page.goto("/requisitions/new");
  await page.locator('input[type="text"]').first().fill("Accounts Executive");
  await page
    .locator("textarea")
    .fill("Requirements:\n- Excel and Tally\n- 3 years of accounting experience\n- B.Com or MBA");
  await page.getByRole("button", { name: /Next: Skills/ }).click();
  await expect(page.getByText("Microsoft Excel")).toBeVisible();
  await expect(page.getByLabel("Minimum education")).toHaveValue("2");
  await expect(page.getByLabel("Minimum years of experience")).toHaveValue("3");

  await page.getByLabel("Minimum years of experience").fill("5");
  const saved = page.waitForResponse((r) => r.url().endsWith("/jobs/") && r.request().method() === "POST");
  await page.getByRole("button", { name: /Next: Add/ }).click();
  await page.getByLabel("Resume files").setInputFiles([
    { name: "one.pdf", mimeType: "application/pdf", buffer: pdf("a") },
    { name: "copy.pdf", mimeType: "application/pdf", buffer: pdf("a") },
    { name: "photo.png", mimeType: "image/png", buffer: Buffer.from("x") },
  ]);
  await page.getByRole("button", { name: /Finish/ }).click();
  const job = await (await saved).json();
  expect(job.requirements_json).toMatchObject({ min_years_experience: 5, edited_by_recruiter: true });
  await expect(page.getByText(/copy.pdf: This file is already in this job/)).toBeVisible();
  await expect(page.getByText(/photo.png: Only PDF and Word/)).toBeVisible();
});
