import path from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { createJob, deleteJob, signIn } from "./helpers";

/** Every page, at laptop and phone width, in both colours: nothing sticks out, axe finds nothing. */
test("all pages fit and are accessible", async ({ page }) => {
  test.setTimeout(300_000);
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(`script error: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));

  await signIn(page);
  const job = await createJob(page, "Accounts Executive");
  await expect(page.getByRole("row")).toHaveCount(3, { timeout: 60_000 });
  const links = await page.locator('td a[href*="/candidates/"]').evaluateAll((all) => all.map((a) => a.getAttribute("href")!));
  const ids = links.map((l) => l.split("/").at(-1)!);
  await page.goto(links[0]!);
  await page.getByRole("button", { name: "Interview invitation" }).click();
  await page.waitForURL(/emails\?id=/);
  const email = new URL(page.url());

  const pages: Record<string, string> = {
    home: "/",
    "how-it-works": "/how-it-works",
    "session-expired": "/session-expired",
    "not-found": "/nothing-here",
    jobs: "/jobs",
    "job-new": "/jobs/new",
    job: job,
    "job-edit": `${job}/edit`,
    candidates: `${job}/candidates`,
    "candidates-add": `${job}/candidates/add`,
    compare: `${job}/compare?ids=${ids.join(",")}`,
    candidate: links[0]!,
    interview: `${links[0]}/interview`,
    pipeline: `${job}/pipeline`,
    emails: email.pathname + email.search,
    audit: "/audit",
    settings: "/settings",
  };
  for (const [width, height] of [
    [1280, 800],
    [390, 844],
  ] as const) {
    await page.setViewportSize({ width, height });
    for (const theme of ["dark", "light"]) {
      await page.evaluate((t) => localStorage.setItem("theme", t), theme);
      for (const [name, address] of Object.entries(pages)) {
        await page.goto(address);
        await expect(page.locator("h1").first()).toBeVisible();
        await page.waitForLoadState("networkidle");
        const where = `${name} at ${width}, ${theme}`;
        const extra = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth
        );
        if (extra > 0) problems.push(`${where}: ${extra}px too wide`);
        const { violations } = await new AxeBuilder({ page }).analyze();
        for (const v of violations) problems.push(`${where}: ${v.id} ${v.nodes.map((n) => n.target).join(" | ")}`);
        if (process.env.SCREENSHOTS)
          await page.screenshot({ path: path.join(process.env.SCREENSHOTS, `${name}-${width}-${theme}.png`), fullPage: true });
      }
    }
  }
  await page.setViewportSize({ width: 1280, height: 800 });
  await deleteJob(page, job);
  expect(problems).toEqual([]);
});
