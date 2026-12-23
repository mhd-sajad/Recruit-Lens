import { expect, test } from "@playwright/test";
import { createJob, deleteJob, PHOTO, RESUMES, signIn } from "./helpers";

test("from a job description to a decision, with evidence", async ({ page }) => {
  test.setTimeout(180_000);
  await signIn(page);
  const job = await createJob(page, `Accounts Executive ${Date.now()}`);

  // Both results arrive while the page is open, best first.
  const rows = page.getByRole("row");
  await expect(rows).toHaveCount(3, { timeout: 60_000 });
  await expect(rows.nth(1)).toContainText("Mira Holm");
  await expect(rows.nth(1)).toContainText("Strong");
  await expect(rows.nth(2)).toContainText("Jonas Weber");
  await expect(rows.nth(2)).toContainText("Tally");

  // The checklist shows the real quote, and the quote opens its place in the resume.
  await page.getByRole("link", { name: "Mira Holm" }).click();
  await expect(page.getByRole("heading", { name: "Mira Holm", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: /Prepared monthly accounts in Tally/ }).click();
  await expect(page.locator("mark")).toContainText("in Tally for 14 branches");
  await page.getByRole("tab", { name: "Questions" }).click();
  await expect(page.getByRole("tabpanel").getByRole("listitem").first()).toContainText("?");

  // What-if changes the shown score and nothing else.
  await page.getByRole("tab", { name: "What-if" }).click();
  await page.getByLabel("Tally").selectOption("not_found");
  await expect(page.getByText("With your changes").locator("..")).toContainText("Partial");

  // A question is answered from this resume, or honestly not at all.
  await page.getByLabel("Your question").fill("Which branches were the accounts for?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText(/14 branches/).first()).toBeVisible({ timeout: 120_000 });

  // A move is saved on the server.
  await page.getByRole("button", { name: "Shortlist", exact: true }).click();
  await page.getByRole("dialog").getByLabel("Note").fill("Strong Tally work");
  await page.getByRole("dialog").getByRole("button", { name: "Shortlist" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  await page.reload();
  await page.getByRole("tab", { name: "Notes and history" }).click();
  await expect(page.getByText("New to Shortlisted")).toBeVisible();
  await expect(page.getByText("Strong Tally work")).toBeVisible();

  // Interview answers survive a reload before they are saved.
  await page.getByRole("link", { name: "Interview page" }).click();
  await page.getByPlaceholder("Answer and notes").first().fill("Explained the closing process well");
  await page.reload();
  await expect(page.getByPlaceholder("Answer and notes").first()).toHaveValue(/closing process/);
  await page.getByLabel("Interviewer").fill("Sam Reed");
  for (const name of ["Overall", "Skills for the job", "Communication"]) {
    await page.getByRole("group", { name }).getByText("4", { exact: true }).click();
  }
  await page.getByLabel("Would you hire this person?").selectOption("hire");
  await page.getByRole("button", { name: "Save feedback" }).click();
  await expect(page.getByText("Sam Reed: Yes, 4 of 5")).toBeVisible();
  await expect(page.getByText(/closing process well/)).toBeVisible();

  // A rejection needs a reason, also from the board.
  await page.goto(`${job}/pipeline`);
  await page.getByLabel("Move Jonas Weber").selectOption("rejected");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Reject" })).toBeDisabled();
  await dialog.getByLabel("Reason").fill("No Tally experience");
  await dialog.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByRole("region", { name: "Rejected" })).toContainText("Jonas Weber");

  // Side by side.
  await page.goto(`${job}/candidates`);
  await page.getByLabel("Compare Mira Holm").check();
  await page.getByLabel("Compare Jonas Weber").check();
  await page.getByRole("link", { name: "Compare 2" }).click();
  const tally = page.getByRole("row", { name: /^Tally/ });
  await expect(tally).toContainText("Met");
  await expect(tally).toContainText("Not found");

  const csv = page.waitForEvent("download");
  await page.goto(`${job}/candidates`);
  await page.getByRole("button", { name: "All as CSV" }).click();
  expect((await csv).suggestedFilename()).toMatch(/\.csv$/);

  await deleteJob(page, job);
});

test("files that cannot be used are named", async ({ page }) => {
  await signIn(page);
  await page.goto("/jobs/new");
  await page.getByLabel("Job title").fill(`Clerk ${Date.now()}`);
  await page.getByLabel("Job description").fill("Requirements:\n- Microsoft Excel\n- 1 year of experience");
  await page.getByRole("button", { name: "Read requirements" }).click();
  await page.getByLabel("Minimum years of experience").fill("5");
  await page.getByRole("button", { name: "Next: resumes" }).click();
  await page.getByLabel("Resume files").setInputFiles([RESUMES[0]!, { ...RESUMES[0]!, name: "copy.pdf" }, PHOTO]);
  await page.getByRole("button", { name: "Create job and check resumes" }).click();
  await expect(page.getByText(/copy.pdf: This file is already in this job/)).toBeVisible();
  await expect(page.getByText(/photo.png: Only PDF and Word/)).toBeVisible();
  await page.getByRole("link", { name: "Go to candidates" }).click();
  await page.waitForURL(/candidates$/);
  const job = new URL(page.url()).pathname.replace(/\/candidates$/, "");
  await page.goto(`${job}/edit`);
  await expect(page.getByLabel("Minimum years of experience")).toHaveValue("5");
  await deleteJob(page, job);
});

test("an email needs approval, and blind review hides who it is for", async ({ page }) => {
  await signIn(page);
  const job = await createJob(page, `Bookkeeper ${Date.now()}`, [RESUMES[0]!]);
  await page.getByRole("link", { name: "Mira Holm" }).click({ timeout: 60_000 });
  await page.getByRole("button", { name: "Interview invitation" }).click();
  await expect(page.getByLabel("To", { exact: true })).toHaveValue("mira.holm@example.com");
  await expect(page.getByRole("button", { name: "Send", exact: true })).toHaveCount(0);
  await page.getByLabel("Subject").fill("Meet the team");
  await page.getByRole("button", { name: "Approve" }).click();
  const send = page.getByRole("button", { name: "Send", exact: true });
  await expect(send).toBeVisible();
  await page.getByLabel("Message").fill("Changed after approval");
  await expect(page.getByText(/needs a new approval/)).toBeVisible();
  await expect(send).toHaveCount(0);

  // Only against a server that has a test mailbox.
  if (process.env.E2E_MAILBOX) {
    await page.getByRole("button", { name: "Approve" }).click();
    await send.click();
    await page.getByRole("dialog").getByRole("button", { name: "Send" }).click();
    await expect(page.getByText(/^Sent \w/).first()).toBeVisible();
    await expect(page.getByLabel("Message")).toBeDisabled();
  }

  await page.goto("/settings");
  const blind = page.getByRole("switch", { name: /Blind review/ });
  await page.getByText("Blind review", { exact: true }).click();
  await expect(blind).toBeChecked();
  try {
    await page.goto(`${job}/candidates`);
    await expect(page.getByRole("link", { name: /^Candidate / })).toBeVisible();
    await expect(page.getByText(/Mira|Holm/)).toHaveCount(0);
    await page.goto("/emails");
    await expect(page.getByText("Emails are closed during blind review")).toBeVisible();
  } finally {
    await page.goto("/settings");
    await page.getByText("Blind review", { exact: true }).click();
    await expect(blind).not.toBeChecked();
  }
  await deleteJob(page, job);
});

test("a visitor signs in and lands on the page they asked for", async ({ page }) => {
  await page.goto("/settings");
  await expect(page).toHaveURL(/\/login\?returnTo=%2Fsettings/);
  await page.getByLabel("Email address").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill("not the password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Invalid email or password");
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();

  // An old access token is renewed quietly.
  await page.evaluate(() => localStorage.setItem("access_token", "expired"));
  await page.goto("/jobs");
  await expect(page.getByRole("heading", { name: "Jobs", level: 1 })).toBeVisible();

  // Without a session that can be renewed the visitor is asked to sign in.
  await page.evaluate(() => {
    localStorage.setItem("access_token", "expired");
    localStorage.setItem("refresh_token", "expired");
  });
  await page.goto("/audit");
  await expect(page.getByRole("heading", { name: "Please sign in again" })).toBeVisible();
});
