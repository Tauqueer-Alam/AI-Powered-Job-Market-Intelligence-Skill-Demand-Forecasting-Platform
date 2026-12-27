import { useState } from "react";
import { Database, ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import {
  count,
  formatDate,
  Panel,
  State,
  Empty,
  sourceName,
  useData,
  endpoint,
} from "./Shared";

export const categories = [
  ["Programming Languages", "Programming Languages"],
  ["AI and Machine Learning", "AI & Machine Learning"],
  ["Generative AI", "Generative AI"],
  ["Databases", "Databases"],
  ["Web Development", "Web Development"],
  ["Cloud and DevOps", "Cloud & DevOps"],
  ["Data Analytics", "Data Analytics"],
  ["Cybersecurity", "Cybersecurity"],
];
export function CategoryOptions() {
  return categories.map(([value, title]) => (
    <option value={value} key={value}>
      {title}
    </option>
  ));
}
export function RankingPicker({ value, change }) {
  return (
    <select
      aria-label="Skill ranking"
      value={value}
      onChange={(e) => change(e.target.value)}
    >
      <option value="demand">Most demanded</option>
      <option value="growth">Fastest growing</option>
      <option value="emerging">Emerging skills</option>
    </select>
  );
}
function belongs(skill, group) {
  if (!group) return true;
  if (group === "Technical Skills") return skill.category !== "Soft Skills";
  if (group === "Web Development")
    return ["Backend Development", "Frontend Development"].includes(
      skill.category,
    );
  return skill.category === group;
}
export function Growth({ params, category, ranking, limit = 100 }) {
  const datesOK =
    !params.start_date ||
    !params.end_date ||
    params.start_date < params.end_date;
  const query = useData(
    datesOK
      ? endpoint("analytics/emerging-skills", {
          ...params,
          limit: 100,
          minimum_skill_sample_size: 20,
        })
      : null,
  );
  if (!datesOK)
    return <Empty>Choose a longer range to compare two periods.</Empty>;
  return (
    <State query={query}>
      {(d) => {
        const rows = d.distribution
          .filter(
            (s) =>
              belongs(s, category) &&
              s.current_job_count >= 3 &&
              (ranking === "growth"
                ? s.previous_job_count >= 3
                : s.previous_job_count === 0),
          )
          .slice(0, limit);
        return (
          <div className="skill-movement">
            <p>
              {formatDate(d.previous_period_start)} –{" "}
              {formatDate(d.previous_period_end)} ·{" "}
              {count(d.previous_sample_size)} postings
              <br />
              {formatDate(d.current_period_start)} –{" "}
              {formatDate(d.current_period_end)} ·{" "}
              {count(d.current_sample_size)} postings
            </p>
            {d.status !== "ok" ? (
              <Empty>
                Waiting for two equal periods with the same boards checked daily
                and at least 20 skill-bearing listings each.
              </Empty>
            ) : (
              <>
                <p>
                  Change in share of all postings, in percentage points.{" "}
                  {ranking === "growth"
                    ? "At least three mentions in each period."
                    : "At least three mentions after none in the previous period."}
                </p>
                {rows.length ? (
                  rows.map((r) => (
                    <div className="evidence-line" key={r.skill}>
                      <span>
                        {r.skill}
                        <small>
                          {r.previous_job_count} → {r.current_job_count}{" "}
                          listings
                        </small>
                      </span>
                      <b>+{r.share_change_pp} pp</b>
                    </div>
                  ))
                ) : (
                  <Empty>No qualifying increases in this category.</Empty>
                )}
              </>
            )}
          </div>
        );
      }}
    </State>
  );
}

export function Coverage({ sources }) {
  return (
    <Panel
      className="coverage"
      title={
        <>
          <Database size={17} /> Data coverage
        </>
      }
    >
      <State query={sources}>
        {(d) => (
          <>
            <p>
              All sources · {count(d.total_collected_jobs)} listings ·{" "}
              {count(d.indexed_jobs)} indexed for job search
            </p>
            <div className="source-checks">
              {Array.from(
                new Set([
                  ...(d.providers || []).map((p) => p.provider),
                  ...(d.checks || []).map((c) => c.source),
                ]),
              ).map((name) => {
                const c = d.checks?.find((x) => x.source === name),
                  p = (d.providers || []).find((x) => x.provider === name);
                const stale =
                  !c || Date.now() - Date.parse(c.checked_at) > 36 * 3600000;
                return (
                  <div key={name}>
                    <div className="evidence-line">
                      <span>
                        {sourceName(name)} · {count(p?.collected_jobs || 0)}
                      </span>
                      <small
                        className={
                          stale || c.failures.length ? "caution" : "good"
                        }
                      >
                        {stale
                          ? "Check overdue"
                          : c.failures.length
                            ? c.failures.length + " failed or partial"
                            : c.sampled
                              ? "Sampled"
                              : "Checked"}
                      </small>
                    </div>
                    {c?.failures.length > 0 && (
                      <small>{c.failures.join(", ")}</small>
                    )}
                  </div>
                );
              })}
            </div>
            <details>
              <summary>Source health and methods</summary>
              <p>
                {["active", "unverified", "removed", "expired"]
                  .map((k) => count(d.status_counts?.[k] || 0) + " " + k)
                  .join(" · ")}
              </p>
              <p>
                {count(d.jobs_with_extracted_skills)} with skill mentions ·{" "}
                {count(d.usable_descriptions)} with full descriptions. Active
                means seen within 48 hours. The collector confirms removals on
                two complete checks. Expiry requires a known deadline.
              </p>
              <p>
                Daily at 07:47 IST. Only publication dates from Greenhouse and
                Ashby enter trends and dated filters. Lever creation dates and
                Youth4work archive dates remain visible in the library.
              </p>
              {d.checks?.map((c) => (
                <p key={c.source}>
                  {sourceName(c.source)} · {c.checked_boards} feed
                  {c.checked_boards === 1 ? "" : "s"} ·{" "}
                  {formatDate(c.checked_at)}
                </p>
              ))}
            </details>
            <Link className="textlink" to="/skill-gap">
              Try the résumé skill gap tool <ArrowUpRight size={14} />
            </Link>
          </>
        )}
      </State>
    </Panel>
  );
}

export function SalaryCompare({ filters }) {
  const [dimension, set] = useState("role");
  const query = useData(
    endpoint("analytics/salaries/compare", { ...filters, dimension }),
  );
  const [all, expand] = useState(false);
  return (
    <section className="pay-compare">
      <div className="split summary">
        <h2>Median annual pay</h2>
        <select
          aria-label="Compare salaries by"
          value={dimension}
          onChange={(e) => {
            set(e.target.value);
            expand(false);
          }}
        >
          {Object.entries({
            role: "Job role",
            experience: "Experience level",
            location: "Location",
            skill: "Technical skill",
            company: "Company",
          }).map(([v, l]) => (
            <option value={v} key={v}>
              {l}
            </option>
          ))}
        </select>
      </div>
      <p>
        Reported INR only, ordered by sample size. Each range contributes its
        midpoint. Small groups can reflect a single offer.
      </p>
      <State
        query={query}
        empty="No comparable annual INR salaries for this selection."
      >
        {(rows) => (
          <>
            {rows.slice(0, all ? rows.length : 8).map((r) => (
              <div className="evidence-line" key={r.label}>
                <span>
                  {r.label}
                  <small>
                    {r.listings} {r.listings === 1 ? "listing" : "listings"}
                  </small>
                </span>
                <b>₹{count(r.median / 100000)} LPA</b>
              </div>
            ))}
            {rows.length > 8 && (
              <button className="textlink" onClick={() => expand(!all)}>
                {all ? "Show fewer" : "Show all " + rows.length}
              </button>
            )}
          </>
        )}
      </State>
    </section>
  );
}

export function ObservedDemand({ points, measure, frequency }) {
  if (!points.length)
    return <Empty>No publication dates in this selection.</Empty>;
  const monthly = frequency === "monthly";
  const index = new Map(points.map((p) => [p.period, p]));
  const end = new Date(points.at(-1).period + "T00:00:00Z");
  const periods = Array.from({ length: 12 }, (_, i) => {
    const date = new Date(end);
    if (monthly) date.setUTCMonth(end.getUTCMonth() - i);
    else date.setUTCDate(end.getUTCDate() - 7 * i);
    return date.toISOString().slice(0, 10);
  }).filter((date) => date >= points[0].period);
  const max = Math.max(
    1,
    ...periods.map((date) => index.get(date)?.[measure] ?? 0),
  );
  return (
    <div className="history-bars" aria-label="Publication-date history">
      {periods.map((date) => {
        const row = index.get(date),
          value = row?.[measure];
        const small = row && row.total_postings < 20;
        return (
          <div className="history-row" key={date}>
            <span>
              {monthly
                ? new Date(date).toLocaleDateString("en-GB", {
                    timeZone: "UTC",
                    month: "short",
                    year: "2-digit",
                  })
                : formatDate(date)}
            </span>
            {row && value != null ? (
              <>
                <div className="track">
                  <div
                    className={small ? "sparse" : ""}
                    style={{ width: (100 * value) / max + "%" }}
                  />
                </div>
                <b>
                  {count(value)}
                  {measure === "share_percent" ? "%" : ""}
                </b>
                <small>
                  {row.observed_job_count} of {row.total_postings} postings
                </small>
              </>
            ) : (
              <small>No observation</small>
            )}
          </div>
        );
      })}
    </div>
  );
}
