import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { ResumeText } from "../components/candidate/Quote";
import { api, SESSION_ENDED } from "./api";
import { fromForm, toForm } from "./requirements";
import { parsePath, safeReturnTo } from "./router";

const read = {
  must_have_skills: ["Python", "AWS or Azure", "SQL"],
  nice_to_have_skills: ["Docker"],
  min_years_experience: 3,
  min_education_rank: 2,
};

test("saving untouched requirements gives back the same weights", () => {
  const weights = { Python: 0.5, "AWS or Azure": 0.3, SQL: 0.2 };
  const saved = fromForm(toForm(read, weights));
  expect(saved).toEqual({ requirements: read, weights });
});

test("equal weights leave room to raise one of them", () => {
  const form = toForm(read, { Python: 0.3333, "AWS or Azure": 0.3333, SQL: 0.3333 });
  expect(form.must.map((m) => m.importance)).toEqual([5, 5, 5]);
  expect(Math.max(...toForm(read, { Python: 0.9, "AWS or Azure": 0.05, SQL: 0.05 }).must.map((m) => m.importance))).toBe(10);
});

test("addresses lead to pages, old ones included", () => {
  expect(parsePath("/jobs/a/candidates/b")).toMatchObject({ page: "candidate", jobId: "a", candidateId: "b" });
  expect(parsePath("/jobs/new").page).toBe("jobNew");
  expect(parsePath("/requisitions").page).toBe("jobs");
  expect(parsePath("/nothing").page).toBe("notFound");
});

test("signing in never leads to another site", () => {
  expect(safeReturnTo("/audit?x=1")).toBe("/audit?x=1");
  for (const bad of ["//evil.example", "/\\evil.example", "https://evil.example", null]) {
    expect(safeReturnTo(bad)).toBe("/jobs");
  }
});

test("a quote is marked even when blind review moved the text", () => {
  render(<ResumeText text="[name] wrote Python tools" place={{ start: 16, end: 28, text: "Python tools" }} />);
  expect(screen.getByText("Python tools").tagName).toBe("MARK");
});

describe("an expired session", () => {
  const answer = (status: number, body: unknown = {}) => new Response(JSON.stringify(body), { status });
  const fetchMock = vi.fn();
  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock.mockReset());
    localStorage.setItem("access_token", "old");
    localStorage.setItem("refresh_token", "r1");
  });
  afterEach(() => vi.unstubAllGlobals());

  test("is renewed once for requests that fail together", async () => {
    fetchMock.mockImplementation((url: string, init: RequestInit) => {
      if (url.endsWith("/auth/refresh")) return Promise.resolve(answer(200, { access_token: "new", refresh_token: "r2" }));
      const fresh = (init.headers as Record<string, string>).Authorization === "Bearer new";
      return Promise.resolve(fresh ? answer(200, []) : answer(401));
    });
    await Promise.all([api.jobs(), api.jobs()]);
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/auth/refresh"))).toHaveLength(1);
  });

  test("ends only when the server refuses to renew it", async () => {
    const ended = vi.fn();
    window.addEventListener(SESSION_ENDED, ended);
    fetchMock.mockImplementation((url: string) => Promise.resolve(answer(url.endsWith("/auth/refresh") ? 503 : 401)));
    await expect(api.jobs()).rejects.toThrow();
    expect(localStorage.getItem("access_token")).toBe("old");
    expect(ended).not.toHaveBeenCalled();

    fetchMock.mockImplementation(() => Promise.resolve(answer(401)));
    await expect(api.jobs()).rejects.toThrow();
    expect(localStorage.getItem("access_token")).toBeNull();
    expect(ended).toHaveBeenCalledOnce();
  });
});
