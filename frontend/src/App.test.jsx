import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { StrictMode } from "react";
import App from "./App";
import { matchResume } from "./components/Resume";
import { api, setAccessToken } from "./api/client";
import { safeUrl } from "./components/Shared";
import { PostingTrends, postingWindow } from "./components/PostingTrends";

const job = {
  id: "abc",
  source: "adzuna",
  title: "Python Engineer",
  company_name: "Example Labs",
  location: "Leeds",
  last_seen_at: "2026-12-04T12:00:00Z",
  posted_at: "2026-12-02",
  description: "Build data tools",
  description_is_snippet: true,
  source_url: "https://example.com",
};
const user = { id: 1, email: "tester@example.com", role: "user" };
const token = { user, access_token: "abc" };
const profile = {
  skills: ["SQL"],
  career_interests: [],
  target_role: "Engineer",
  full_name: "T Tester",
};
const metadata = { sample_size: 4 };
let loggedIn, requests, saved, history, failNext, liveSearch, weeklyGrowth;
function route(path, method, data, url) {
  if (path === "auth/refresh") return loggedIn ? token : null;
  if (path === "auth/login" || path === "auth/register") {
    loggedIn = true;
    return token;
  }
  if (path === "auth/me/profile") return profile;
  if (path === "auth/me/password" || path === "auth/logout") return {};
  if (path === "jobs/saved") return saved;
  if (path === "jobs/saved/abc") {
    saved = method === "put" ? [job] : [];
    return job;
  }
  if (path === "jobs/abc") return job;
  if (path === "jobs/abc/skills")
    return [{ canonical_name: "Python", extraction_method: "title_only" }];
  if (path === "jobs")
    return {
      jobs: [
        {
          ...job,
          source: "jsearch",
          id: null,
          source_job_id: "test",
          last_seen_at: null,
        },
      ],
      page_size: 10,
      total_results: 230,
    };
  if (path === "jobs/library")
    return { jobs: [job], page_size: 12, total_results: 1 };
  if (path === "analytics/data-sources")
    return {
      unique_jobs: 4,
      total_collected_jobs: 4,
      indexed_jobs: 2,
      providers: [{ provider: "greenhouse", collected_jobs: 4 }],
      live_search: liveSearch,
      last_successful_sync: "2026-12-03",
      jobs_with_extracted_skills: 3,
      usable_descriptions: 1,
    };
  if (path === "analytics/overview")
    return {
      ...weeklyGrowth,
      countries: ["GB"],
      total_jobs: 4,
      total_companies: 2,
      total_skills: 1,
      total_locations: 2,
      snippet_jobs: 3,
      jobs_with_skill_data: 3,
    };
  if (path === "analytics/trends") {
    const interval = new URL(url, "https://test.local").searchParams.get(
      "interval",
    );
    const period = {
      monthly: "2026-11",
      weekly: "2026-11-30/2026-12-06",
      daily: "2026-12-01",
    }[interval];
    const point = (n) => ({
      period,
      count: n,
      skills: 1,
      locations: 1,
      companies: 1,
    });
    return {
      metadata: { dated_sample_size: 4 },
      breakdown: [point(4)],
      sources: [
        {
          source: "greenhouse",
          dated_count: 1,
          peak_date: "2026-11-05",
          peak_count: 1,
          breakdown: [point(1)],
        },
        {
          source: "ashby",
          dated_count: 3,
          peak_date: "2026-11-09",
          peak_count: 3,
          breakdown: [point(3)],
        },
      ],
    };
  }
  if (
    path === "analytics/skills" ||
    path === "analytics/programming-languages"
  ) {
    const params = new URL(url, "https://test.local").searchParams;
    const skill =
      params.get("category") === "Soft Skills" ? "Communication" : "Python";
    return {
      metadata,
      distribution: [
        { skill, job_count: 3 },
        ...(params.get("include_all") === "true"
          ? Array.from({ length: 55 }, (_, i) => ({
              skill: "Tool " + (i + 1),
              job_count: 1,
            }))
          : []),
      ],
      jobs_with_skill_data: 3,
    };
  }
  if (path === "analytics/locations")
    return { metadata, distribution: [{ label: "Leeds", count: 3 }] };
  if (path === "analytics/salaries")
    return {
      metadata,
      verified_summary: {
        valid_salary_records: 1,
        average_salary: 44000,
        currency: "GBP",
        salary_period: "year",
      },
      groups: [
        {
          sample_count: 1,
          currency: "GBP",
          salary_period: "year",
          is_predicted: false,
          median_representative_salary: 44000,
        },
        { sample_count: 3, currency: "Unspecified", salary_period: "hour" },
      ],
    };
  if (path === "skills")
    return [
      { skill_id: 1, skill: "Python" },
      { skill_id: 2, skill: "SQL" },
      { skill_id: 3, skill: "Java" },
    ];
  if (path === "forecasts/skills/2")
    return {
      skill: "SQL",
      status: "ok",
      historical: [{ period: "2026-12-01", observed_job_count: 8 }],
      forecast: [{ period: "2027-01-01", predicted_job_count: 9 }],
      required_observations: 24,
    };
  if (path === "forecasts/skills/1" || path === "forecasts/skills/3")
    return {
      skill: path.endsWith("/1") ? "Python" : "Java",
      status: "insufficient_history",
      historical: [
        {
          period: "2026-11-01",
          observed_job_count: 6,
          total_postings: 24,
          share_percent: 25,
        },
      ],
      forecast: [],
      required_observations: 24,
    };
  if (path === "analytics/salaries/compare")
    return [{ label: "Engineer", median: 600000, listings: 3 }];
  if (path === "analytics/emerging-skills")
    return {
      status: "insufficient_history",
      distribution: [],
      current_sample_size: 4,
      previous_sample_size: 0,
    };
  if (path === "skills/gap" || path === "skills/gap/preview")
    return {
      target_role: "Engineer",
      role_job_sample_size: 4,
      role_skill_sample_size: 3,
      matched_skills: ["SQL"],
      missing_skills: [
        { skill: "Python", priority: "high", demand_share: 0.5, job_count: 2 },
      ],
      status: "ok",
    };
  if (path === "assistant/status")
    return {
      retrieval: "semantic",
      guide_match: true,
      generation_configured: true,
    };
  if (path === "assistant/public/messages" && data.content === "Hi")
    return { answer: "Hi! How can I help?", model_name: null, citations: [] };
  if (path === "assistant/public/messages")
    return {
      answer: "Local answer",
      citations: [{ title: "Guide", chunk_index: 0 }],
    };
  if (path === "assistant/sessions")
    return method === "get" ? [{ id: 1, title: "Career question" }] : { id: 1 };
  if (path === "assistant/sessions/1/messages") {
    if (method === "post")
      history = [
        { role: "user", content: data.content },
        {
          role: "assistant",
          content: "A cited answer",
          citations: [{ title: "Guide", chunk_index: 0 }],
        },
      ];
    return history;
  }
  throw Error("Unmocked " + path);
}
beforeEach(() => {
  weeklyGrowth = null;
  liveSearch = null;
  loggedIn = false;
  requests = [];
  saved = [];
  history = [];
  failNext = false;
  window.scrollTo = vi.fn();
  Element.prototype.scrollIntoView = vi.fn();
  api.defaults.adapter = async (config) => {
    const path = config.url.split("?")[0].replace("/api/v1/", "");
    requests.push(config);
    const data = route(
      path,
      config.method,
      config.data && JSON.parse(config.data),
      config.url,
    );
    if (data === null || failNext === path) {
      failNext = false;
      throw {
        response: {
          status: data === null ? 401 : 503,
          data: { error: { message: "Unavailable" } },
        },
        config,
      };
    }
    return { data, status: 200, statusText: "OK", headers: {}, config };
  };
});
afterEach(() => {
  cleanup();
  setAccessToken(null);
});
const start = (path, auth = false) => {
  loggedIn = auth;
  render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </StrictMode>,
  );
  return userEvent.setup();
};
const button = (name) => screen.getByRole("button", { name });
const heading = (name) => screen.findByRole("heading", { name, level: 1 });
test("overview changes metrics and intervals without duplicate refresh", async () => {
  const ui = start("/");
  await screen.findByRole("button", { name: "Job listings 4" });
  await ui.click(button(/Companies 2/));
  await screen.findByText("Companies by posting date");
  await ui.click(button("weekly"));
  await screen.findByText(/calendar weeks/);
  expect(requests.filter((r) => r.url.endsWith("/refresh"))).toHaveLength(1);
  await ui.selectOptions(screen.getByLabelText("Posting date range"), "30");
  await waitFor(() =>
    expect(requests.some((r) => r.url.includes("start_date=2026-11-04"))).toBe(
      true,
    ),
  );
});
test("job trends show original publication dates and keep the unmodified total accessible", async () => {
  const ui = start("/");
  const selector = await screen.findByLabelText("Posting source");
  await screen.findByRole("group", { name: /Nov 2026, Job listings · 1/ });
  expect(selector.value).toBe("greenhouse");
  expect(requests.some((r) => r.url.includes("include_sources=true"))).toBe(
    true,
  );
  await ui.click(screen.getByText("Why Greenhouse?"));
  await screen.findByText(/3 of 3 Ashby listings share 9 Nov 2026/);
  await ui.selectOptions(selector, "");
  await screen.findByRole("group", {
    name: /Nov 2026, Job listings · 4, Greenhouse · 1, Ashby · 3/,
  });
  await screen.findByText(/3 Ashby listings share 9 Nov 2026/);
  await ui.selectOptions(selector, "ashby");
  await screen.findByRole("group", { name: /Nov 2026, Job listings · 3/ });
  expect(button("Job listings 4")).toBeTruthy();
});
test("trends switch chart type locally and remember interval and comparison choices", async () => {
  const ui = start("/");
  await screen.findByRole("group", { name: /Nov 2026, Job listings · 1/ });
  const trendRequests = () =>
    requests.filter((r) => r.url.includes("analytics/trends")).length;
  const initialRequests = trendRequests();
  expect(button("Bar chart").getAttribute("aria-pressed")).toBe("true");
  await ui.click(button("Compare companies"));
  expect(button("Line chart").getAttribute("aria-pressed")).toBe("true");
  expect(document.querySelectorAll(".posting-line")).toHaveLength(2);
  await ui.click(button("Bar chart"));
  expect(document.querySelector(".bar-mode .company-mark")).toBeTruthy();
  await ui.click(button("Compare companies"));
  await ui.click(button("Line chart"));
  expect(document.querySelectorAll(".posting-line")).toHaveLength(1);
  expect(trendRequests()).toBe(initialRequests);
  await ui.click(button("daily"));
  await screen.findByText(/calendar days/);
  expect(button("Line chart").getAttribute("aria-pressed")).toBe("true");
  await ui.click(button("Bar chart"));
  await ui.click(button("weekly"));
  await screen.findByText(/calendar weeks/);
  expect(button("Line chart").getAttribute("aria-pressed")).toBe("true");
  await ui.click(button("daily"));
  await screen.findByText(/calendar days/);
  expect(button("Bar chart").getAttribute("aria-pressed")).toBe("true");
});
test("both lines break at gaps, show zero and dash only the partial segment", async () => {
  const rows = postingWindow(
    [
      { period: "2026-01", count: 4, companies: 2 },
      { period: "2026-03", count: 5, companies: 3 },
      { period: "2026-04", count: 6, companies: 4 },
      { period: "2026-05", count: 3, companies: 0 },
    ],
    "monthly",
    "2026-01-01",
    "2026-05-15",
  );
  const { container } = render(
    <PostingTrends
      rows={rows}
      field="count"
      label="Job listings"
      chartType="line"
      interval="monthly"
      feeds={[]}
      comparison
    />,
  );
  const series = container.querySelectorAll(".posting-line");
  expect(series).toHaveLength(2);
  for (const svg of series) {
    const segments = svg.querySelectorAll("line");
    expect(segments).toHaveLength(2);
    expect(segments[0].getAttribute("x1")).toBe("50");
    expect(segments[0].hasAttribute("stroke-dasharray")).toBe(false);
    expect(segments[1].hasAttribute("stroke-dasharray")).toBe(true);
  }
  const gap = screen.getByRole("group", {
    name: /Feb 2026, No recorded listings/,
  });
  gap.focus();
  await userEvent.setup().keyboard("{ArrowRight}");
  expect(document.activeElement.getAttribute("aria-label")).toContain(
    "Mar 2026, Job listings · 5, 3 companies",
  );
  expect(
    screen.getByRole("group", {
      name: /May 2026, Job listings · 3, 0 companies, Partial period/,
    }),
  ).toBeTruthy();
});
test("the chart keeps calendar gaps and marks partial periods across month and year boundaries", () => {
  const rows = postingWindow(
    [
      { period: "2025-12", count: 4 },
      { period: "2026-02", count: 2 },
    ],
    "monthly",
    "2025-12-08",
    "2026-02-26",
  );
  expect(rows.map((r) => [r.period, r.count, r.partial])).toEqual([
    ["2025-12", 4, true],
    ["2026-01", undefined, false],
    ["2026-02", 2, true],
  ]);
  const weeks = postingWindow(
    [{ period: "2025-12-29/2026-01-04", count: 3 }],
    "weekly",
    "2025-12-29",
    "2026-01-06",
  );
  expect(weeks.map((r) => [r.period, r.count, r.partial])).toEqual([
    ["2025-12-29/2026-01-04", 3, false],
    ["2026-01-05/2026-01-11", undefined, true],
  ]);
});
test("weekly growth shows the matched dates even when the archive updated later", async () => {
  weeklyGrowth = {
    job_growth_percent: -10,
    growth_as_of: "2026-11-29",
    growth_boards: 2,
    growth_previous: 10,
    growth_current: 9,
  };
  const ui = start("/");
  const card = await screen.findByRole("button", { name: /Job growth -10%/ });
  expect(card.textContent).toMatch(/22\s*–\s*29 Nov 2026/);
  expect(card.textContent).toContain("2 Greenhouse boards");
  await ui.click(card);
  await screen.findByText(/Openings went from 10 to 9/);
});
test("home defaults to technical skills and changes ranking with the category", async () => {
  const ui = start("/");
  await screen.findByRole("link", { name: "Python 75%" });
  const latest = () =>
    new URL(
      requests.filter((r) => r.url.includes("analytics/skills?")).at(-1).url,
      "https://test.local",
    ).searchParams;
  expect(button("Technical").getAttribute("aria-pressed")).toBe("true");
  expect(latest().get("category")).toBe("Technical Skills");
  expect(latest().get("limit")).toBe("5");
  await ui.click(button("Soft skills"));
  await screen.findByRole("link", { name: "Communication 75%" });
  expect(
    screen
      .getByRole("link", { name: /Top skill Communication/ })
      .getAttribute("href"),
  ).toBe("/jobs?skill=Communication");
  await ui.click(button("All"));
  await screen.findByRole("link", { name: "Python 75%" });
  expect(latest().has("category")).toBe(false);
});
test("skill filters reach the full list and the linked job search", async () => {
  const ui = start("/");
  await ui.click(button("Skill filters"));
  await ui.type(screen.getByLabelText("Role"), "Engineer");
  await ui.type(screen.getByLabelText("Location"), "Bengaluru");
  await ui.type(screen.getByLabelText("Posted from"), "2026-12-01");
  await ui.type(screen.getByLabelText("Posted to"), "2026-11-29");
  await ui.click(button("Apply filters"));
  await screen.findByText(/Choose an end date/);
  await ui.clear(screen.getByLabelText("Posted to"));
  await ui.type(screen.getByLabelText("Posted to"), "2026-12-03");
  await ui.click(button("Apply filters"));
  await screen.findByText(/Engineer · Bengaluru/);
  const more = screen
    .getAllByRole("link", { name: "View all" })
    .find((link) => link.getAttribute("href").startsWith("/analytics/skills"));
  await ui.click(more);
  await heading("Skill demand");
  expect(screen.getByLabelText("Job title").value).toBe("Engineer");
  expect(screen.getByLabelText("Location").value).toBe("Bengaluru");
  expect(screen.getByLabelText("From").value).toBe("2026-12-01");
  expect(screen.getByLabelText("To").value).toBe("2026-12-03");
  await ui.click(await screen.findByText("Tool 55"));
  await heading("Job explorer");
  await screen.findByText(job.title);
  const library = requests
    .filter((r) => r.url.includes("jobs/library?"))
    .at(-1);
  const params = new URL(library.url, "https://test.local").searchParams;
  expect(Object.fromEntries(params)).toMatchObject({
    role: "Engineer",
    location: "Bengaluru",
    skill: "Tool 55",
    start_date: "2026-12-01",
    end_date: "2026-12-03",
  });
});
test("home preserves posting dates for salaries and skill links", async () => {
  const ui = start("/");
  await screen.findByText("£44,000");
  await ui.click(button(/Job growth/));
  await screen.findByText(/repeated collections/);
  await ui.selectOptions(screen.getByLabelText("Posting date range"), "6");
  const skill = await screen.findByRole("link", { name: "Python 75%" });
  expect(skill.getAttribute("href")).toBe(
    "/jobs?start_date=2026-07-01&end_date=2026-12-03&skill=Python",
  );
  await ui.click(screen.getByRole("link", { name: "View details" }));
  await heading("Salary insights");
  expect(screen.getByLabelText("From").value).toBe("2026-07-01");
  expect(screen.getByLabelText("To").value).toBe("2026-12-03");
  await ui.click(button("Reset"));
  expect(screen.getByLabelText("From").value).toBe("");
  await waitFor(() => expect(requests.at(-1).url).not.toContain("start_date"));
});
test("home compares estimates separately and carries selections into Forecasts", async () => {
  const ui = start("/");
  const graph = await screen.findByRole("group", {
    name: "Forecast skill mentions",
  });
  expect(graph.textContent).toContain("SQL · 9");
  expect(graph.textContent).not.toContain("Python · 25%");
  await ui.selectOptions(screen.getByLabelText("Demand skill 1"), "2");
  expect(screen.getByLabelText("Demand skill 2").value).toBe("1");
  await ui.selectOptions(screen.getByLabelText("Demand frequency"), "weekly");
  await ui.click(screen.getByRole("link", { name: "Demand forecasting" }));
  await heading("Demand forecasts");
  expect((await screen.findByLabelText("Skill")).value).toBe("2");
  expect(screen.getByLabelText("Frequency").value).toBe("weekly");
});
test("home labels historical data when neither skill has a forecast", async () => {
  const ui = start("/");
  await ui.selectOptions(await screen.findByLabelText("Demand skill 2"), "3");
  const graph = await screen.findByRole("group", {
    name: "Observed skill mentions",
  });
  expect(graph.textContent).toContain("Java · 25%");
  expect(graph.textContent).toContain("Python · 25%");
  await screen.findByText(/Forecasts need 24 consecutive months/);
  await screen.findByText(/3 Ashby postings in this sample share 9 Nov 2026/);
});
test.each([false, true])(
  "home chat sends a question, signed in = %s",
  async (signed) => {
    const ui = start(signed ? "/dashboard" : "/", signed);
    await ui.click(
      await screen.findByRole("button", {
        name: "What skills should I work on?",
      }),
    );
    await screen.findByText(signed ? "A cited answer" : "Local answer");
    if (signed) {
      await ui.click(screen.getByRole("link", { name: "Open full assistant" }));
      await heading("AI career assistant");
      await screen.findByText("A cited answer");
    } else {
      expect(requests.some((r) => r.url.includes("assistant/sessions"))).toBe(
        false,
      );
      await ui.click(button("New chat"));
      expect(screen.queryByText("Local answer")).toBeNull();
    }
  },
);
test("dashboard enforces authentication and returns after sign-in", async () => {
  const ui = start("/dashboard");
  await heading("Welcome back");
  await ui.type(screen.getByLabelText("Email address"), user.email);
  await ui.type(screen.getByLabelText("Password"), "sample-password");
  await ui.click(button("Sign in"));
  await heading("Market overview");
});
test.each(["/login", "/register"])(
  "%s reveals and re-masks a typed password without submitting",
  async (path) => {
    const ui = start(path);
    const input = await screen.findByLabelText("Password");
    await ui.type(input, "sample-password");
    expect(input.type).toBe("password");
    const toggle = button("Show password");
    expect(toggle.getAttribute("aria-controls")).toBe(input.id);
    expect(toggle.closest("label")).toBeNull();
    await ui.click(toggle);
    expect(input.type).toBe("text");
    expect(input.value).toBe("sample-password");
    expect(document.activeElement).toBe(input);
    await ui.click(button("Hide password"));
    expect(input.type).toBe("password");
    expect(input.value).toBe("sample-password");
    await ui.tab();
    expect(document.activeElement).toBe(toggle);
    await ui.keyboard("{Enter}");
    expect(input.type).toBe("text");
    await ui.keyboard(" ");
    expect(input.type).toBe("password");
    expect(requests.some((r) => r.url.endsWith(path))).toBe(false);
  },
);
test("registration and password visibility", async () => {
  const ui = start("/register");
  await ui.type(screen.getByLabelText("Full name"), "Example User");
  await ui.type(screen.getByLabelText("Email address"), user.email);
  await ui.click(button("Show password"));
  await ui.type(screen.getByLabelText("Password"), "sample-password");
  await ui.click(button("Create account"));
  await heading("Market overview");
});
test("global search opens the library and detail page", async () => {
  const ui = start("/");
  await ui.type(screen.getByLabelText(/Search jobs/), "Python{enter}");
  await heading("Job explorer");
  expect(requests.some((r) => r.url.includes("library?q=Python"))).toBe(true);
  await ui.click(await screen.findByText(job.title));
  await heading(job.title);
  await screen.findByText("Provider excerpt");
  expect(screen.getByText("Visit original listing").getAttribute("href")).toBe(
    job.source_url,
  );
  expect(safeUrl("javascript:alert(0)")).toBe(null);
});
const liveRequests = () =>
  requests.filter((r) => r.url.startsWith("/api/v1/jobs?"));
test("the recent filter checks stored jobs without using provider quota", async () => {
  const ui = start("/jobs");
  await screen.findByText(/Last seen 0?4 Dec 2026/);
  expect(screen.queryByRole("option", { name: /JSearch/ })).toBeNull();
  await ui.selectOptions(screen.getByLabelText("Job source"), "recent");
  await ui.click(button("Search"));
  await waitFor(() =>
    expect(requests.some((r) => r.url.includes("recently_seen=true"))).toBe(
      true,
    ),
  );
  expect(liveRequests()).toHaveLength(0);
});
test("guest live search requires sign-in", async () => {
  liveSearch = "jsearch";
  const ui = start("/jobs");
  await screen.findByRole("option", { name: /JSearch/ });
  await ui.selectOptions(screen.getByLabelText("Job source"), "provider");
  await screen.findByText("Sign in to use JSearch");
  expect(button("Search").disabled).toBe(true);
  expect(liveRequests()).toHaveLength(0);
});
test("only a signed-in submit requests live results, once, without bookmarks", async () => {
  liveSearch = "jsearch";
  const ui = start("/jobs?source=provider&q=Engineer", true);
  await screen.findByRole("option", { name: /JSearch/ });
  await ui.selectOptions(screen.getByLabelText("Job source"), "provider");
  await screen.findByText(/Enter a role/);
  expect(liveRequests()).toHaveLength(0);
  await ui.click(button("Search"));
  await screen.findByText("View vacancy");
  expect(liveRequests()).toHaveLength(1);
  expect(liveRequests()[0].url).toContain(
    "title=Engineer&country=in&page=1&page_size=10",
  );
  expect(screen.queryByRole("button", { name: /Save Python/ })).toBeNull();
});
test("bookmarks can be saved, revisited and removed", async () => {
  const ui = start("/jobs", true);
  await screen.findByText(job.title);
  await ui.click(await screen.findByRole("button", { name: /Save Python/ }));
  await screen.findByRole("button", { name: /Unsave Python/ });
  await ui.click(screen.getByRole("link", { name: /Saved jobs/ }));
  await heading("Saved jobs");
  await ui.click(await screen.findByRole("button", { name: /Unsave Python/ }));
  await screen.findByText(/Bookmark jobs/);
});
test.each([
  ["skills", "Python"],
  ["locations", "Leeds"],
  ["salary", "44,000"],
])(
  "analytics %s displays comparable results and applies filters",
  async (kind, text) => {
    const ui = start("/analytics/" + kind);
    await screen.findByText(text);
    await ui.type(screen.getByLabelText("Job title"), "Engineer");
    await ui.click(button("Apply"));
    await waitFor(() =>
      expect(requests.some((r) => r.url.includes("role=Engineer"))).toBe(true),
    );
  },
);
test("forecasts display observation length and request the chosen cadence", async () => {
  const ui = start("/forecast");
  await screen.findByText(/1 observation ·/);
  await ui.selectOptions(screen.getByLabelText("Frequency"), "weekly");
  await waitFor(() =>
    expect(requests.some((r) => r.url.includes("frequency=weekly"))).toBe(true),
  );
});
test("skill gap defaults to profile and returns matched and missing skills", async () => {
  const ui = start("/skill-gap", true);
  await screen.findByDisplayValue("SQL");
  await ui.click(button("Compare skills"));
  await screen.findByText(/50% of skill-bearing jobs/);
});
test("profile skills are normalized before saving", async () => {
  const ui = start("/profile", true);
  await ui.type(await screen.findByDisplayValue("SQL"), ", Python, SQL");
  await ui.click(button("Save changes"));
  await screen.findByText("Profile saved");
  expect(
    JSON.parse(requests.find((r) => r.method === "put").data).skills,
  ).toEqual(["SQL", "Python"]);
});
test("settings reveals only the selected password field", async () => {
  const ui = start("/settings", true);
  await heading("Account settings");
  const fields = [
    ["Current password", "current password"],
    ["New password", "new password"],
    ["Confirm new password", "password confirmation"],
  ];
  const inputs = fields.map(([label]) => screen.getByLabelText(label));
  for (const [index, [, name]] of fields.entries()) {
    await ui.type(inputs[index], "sample-password");
    await ui.click(button("Show " + name));
    for (const [i, input] of inputs.entries())
      expect(input.type).toBe(i === index ? "text" : "password");
    await ui.click(button("Hide " + name));
    expect(inputs[index].type).toBe("password");
    expect(inputs[index].value).toBe("sample-password");
  }
  expect(requests.some((r) => r.method === "put")).toBe(false);
});
test("account protection prevents mismatched password submissions", async () => {
  const ui = start("/settings", true);
  await heading("Account settings");
  for (const [label, value] of [
    ["Current password", "example1"],
    ["New password", "test-password1"],
    ["Confirm new password", "test-password2"],
  ])
    await ui.type(screen.getByLabelText(label), value);
  await ui.click(button("Update password"));
  await screen.findByText(/do not match/);
  expect(requests.some((r) => r.method === "put")).toBe(false);
});
test("a guest can follow a greeting with a suggested question and sign in for Gemini", async () => {
  const ui = start("/assistant");
  await ui.type(await screen.findByLabelText("Message"), "Hi{enter}");
  await screen.findByText("Hi! How can I help?");
  expect(screen.queryByText("Local evidence")).toBeNull();
  screen.getByRole("group", { name: "Suggested questions" });
  await ui.click(button("Which skills are in demand?"));
  await screen.findByText("Local answer");
  expect(
    screen.queryByRole("group", { name: "Suggested questions" }),
  ).toBeNull();
  await ui.click(screen.getByRole("link", { name: /Sign in for Gemini/ }));
  await heading("Welcome back");
  await ui.type(screen.getByLabelText("Email address"), user.email);
  await ui.type(screen.getByLabelText("Password"), "sample-password");
  await ui.click(button("Sign in"));
  await heading("AI career assistant");
  await screen.findByText(/Gemini with local fallback/);
});
test.each([false, true])(
  "assistant displays citations, signed in = %s",
  async (signed) => {
    const ui = start("/assistant", signed);
    await screen.findByText(
      signed ? /Gemini with local fallback/ : /Sign in for Gemini/,
    );
    await ui.click(await screen.findByText(/build a data analyst portfolio/));
    await screen.findByText(signed ? "A cited answer" : "Local answer");
    await screen.findByText(/Guide · 1/);
  },
);
test("failed requests are recoverable", async () => {
  const ui = start("/jobs");
  await screen.findByText(job.title);
  failNext = "jobs/library";
  await ui.click(button("Search"));
  await screen.findByText("Unavailable");
  await ui.click(button("Retry"));
  await screen.findByText(job.title);
});

test("résumé matching recognizes aliases and does not confuse JavaScript with Java", () => {
  expect(
    matchResume("JavaScript, AWS, C++.", [
      { skill: "Java", aliases: ["Java"] },
      { skill: "JavaScript", aliases: ["JavaScript"] },
      { skill: "Amazon Web Services", aliases: ["AWS"] },
      { skill: "C++", aliases: ["C++"] },
    ]),
  ).toEqual(["JavaScript", "Amazon Web Services", "C++"]);
});
test("guest skill comparison does not request a saved profile", async () => {
  const ui = start("/skill-gap");
  await ui.type(await screen.findByLabelText("Target role"), "Engineer");
  await ui.type(screen.getByLabelText(/Existing skills/), "SQL");
  await ui.click(button("Compare skills"));
  await screen.findByText("50% skill match");
  expect(requests.some((r) => r.url.endsWith("auth/me/profile"))).toBe(false);
  expect(requests.some((r) => r.url.endsWith("skills/gap/preview"))).toBe(true);
});
test("skills wait for comparable periods before displaying growth", async () => {
  const ui = start("/");
  await ui.selectOptions(
    await screen.findByLabelText("Skill ranking"),
    "growth",
  );
  await screen.findByText(/Waiting for two equal/);
  await ui.selectOptions(
    screen.getByLabelText("Detailed skill category"),
    "Cybersecurity",
  );
  expect(requests.some((r) => r.url.includes("category=Cybersecurity"))).toBe(
    true,
  );
});
test("forecast shows a skill share and denominator", async () => {
  const ui = start("/forecast");
  await screen.findByText("6 of 24 postings");
  expect(screen.getByText("25%")).toBeTruthy();
  await ui.selectOptions(
    screen.getByLabelText("Measure"),
    "observed_job_count",
  );
  expect(screen.getByText("6")).toBeTruthy();
});
test("explorer sends structured filters alongside natural search", async () => {
  const ui = start("/jobs");
  await ui.click(await screen.findByText("More filters"));
  await ui.type(
    screen.getByLabelText("Role, company or skill"),
    "Python developer jobs in Gurugram",
  );
  await ui.selectOptions(screen.getByLabelText("Experience"), "entry");
  await ui.selectOptions(screen.getByLabelText("Job type"), "full-time");
  await ui.selectOptions(screen.getByLabelText("Work mode"), "hybrid");
  await ui.type(screen.getByLabelText("Required skills"), "SQL");
  await ui.click(button("Apply filters"));
  await waitFor(() =>
    expect(
      requests.some(
        (r) =>
          r.url.includes("work_mode=hybrid") &&
          r.url.includes("job_type=full-time") &&
          r.url.includes("experience_level=entry") &&
          r.url.includes("skill=SQL") &&
          r.url.includes("semantic=true"),
      ),
    ).toBe(true),
  );
});
