import { expect, type Page } from "@playwright/test";

/** A small real PDF with one line of text per entry. */
export function pdf(lines: string[]): Buffer {
  const text = lines.map((l) => `(${l.replace(/[()\\]/g, "\\$&")}) Tj T*`).join("\n");
  const stream = `BT /F1 11 Tf 14 TL 60 760 Td\n${text}\nET`;
  const objects = [
    "<</Type/Catalog/Pages 2 0 R>>",
    "<</Type/Pages/Kids[3 0 R]/Count 1>>",
    "<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
    `<</Length ${stream.length}>>\nstream\n${stream}\nendstream`,
    "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
  ];
  let out = "%PDF-1.4\n";
  const offsets = objects.map((o, i) => {
    const at = out.length;
    out += `${i + 1} 0 obj\n${o}\nendobj\n`;
    return at;
  });
  const xref = out.length;
  out += `xref\n0 6\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
  return Buffer.from(`${out}trailer<</Size 6/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF`);
}

const file = (name: string, buffer: Buffer) => ({ name, mimeType: "application/pdf", buffer });

export const RESUMES = [
  file(
    "mira.pdf",
    pdf([
      "Mira Holm",
      "mira.holm@example.com | +44 20 7946 0101",
      "",
      "EXPERIENCE",
      "Senior Accountant, Northwind Ltd, Jan 2017 - Dec 2023",
      "Prepared monthly accounts in Tally for 14 branches.",
      "Built Excel models that cut closing time from 9 to 4 days.",
      "",
      "EDUCATION",
      "Bachelor of Commerce, 2016",
      "",
      "SKILLS",
      "Excel, Tally, SAP",
    ])
  ),
  file(
    "jonas.pdf",
    pdf([
      "Jonas Weber",
      "jonas.weber@example.com | +44 20 7946 0102",
      "",
      "EXPERIENCE",
      "Accounts Assistant, Fabrikam, Jan 2021 - Dec 2023",
      "Recorded supplier invoices in Excel.",
      "",
      "EDUCATION",
      "Bachelor of Commerce, 2020",
    ])
  ),
];
export const PHOTO = { name: "photo.png", mimeType: "image/png", buffer: Buffer.from("x") };

export async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Jobs", level: 1 })).toBeVisible();
  // A test that failed half way may have left blind review on.
  await page.goto("/settings");
  const blind = page.getByRole("switch", { name: /Blind review/ });
  if (await blind.isChecked()) await page.getByText("Blind review", { exact: true }).click();
  await expect(blind).not.toBeChecked();
}

/** Create a job through the screens and return its address. */
export async function createJob(page: Page, title: string, files = RESUMES): Promise<string> {
  await page.goto("/jobs/new");
  await page.getByLabel("Job title").fill(title);
  await page
    .getByLabel("Job description")
    .fill("Requirements:\n- Excel and Tally\n- 3 years of accounting experience\n- B.Com or MBA");
  await page.getByRole("button", { name: "Read requirements" }).click();
  await expect(page.getByLabel("Minimum years of experience")).toHaveValue("3");
  await page.getByRole("button", { name: "Next: resumes" }).click();
  await page.getByLabel("Resume files").setInputFiles(files);
  await page.getByRole("button", { name: "Create job and check resumes" }).click();
  await page.waitForURL(/\/jobs\/[^/]+\/candidates$/);
  return new URL(page.url()).pathname.replace(/\/candidates$/, "");
}

export async function deleteJob(page: Page, job: string) {
  await page.goto(`${job}/edit`);
  await page.getByRole("button", { name: "Delete job" }).click();
  await page.getByRole("button", { name: "Delete everything" }).click();
  await page.waitForURL("**/jobs");
}
