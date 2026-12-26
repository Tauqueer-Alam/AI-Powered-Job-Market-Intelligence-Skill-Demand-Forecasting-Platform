import { useState } from "react";
import {
  ArrowRight,
  BriefcaseBusiness,
  Building2,
  MapPin,
  Trophy,
  Star,
  TrendingUp,
  ChartSpline,
  Info,
  CalendarDays,
  Download,
  ChevronDown,
  Check,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Chart, Sparkline, Bars } from "../components/Charts";
import {
  useData,
  endpoint,
  withParams,
  formatDate,
  Header,
  Notice,
  count,
  State,
  Panel,
} from "../components/Shared";
import { JobList } from "./Jobs";
import { useSaved } from "../components/AppShell";
import Assistant from "./Assistant";
import { SalaryPreview, DemandPreview } from "../components/MarketPreviews";
import "./dashboard.css";
const metrics = [
  ["count", "Job listings", "total_jobs", BriefcaseBusiness, "green"],
  ["companies", "Companies", "total_companies", Building2, "blue"],
  ["skills", "Unique skills", "total_skills", null, "purple"],
  ["locations", "Locations", "total_locations", null, "orange"],
];
function exportCSV(rows) {
  const lines = [
    "Period,Listings,Companies,Skills,Locations",
    ...rows.map((r) =>
      [r.period, r.count, r.companies, r.skills, r.locations].join(","),
    ),
  ];
  const url = URL.createObjectURL(
    new Blob([lines.join("\r\n")], { type: "text/csv" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "talenttrend-postings.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function More({ to, children = "View all" }) {
  return (
    <Link className="textlink" to={to}>
      {children}
      <ArrowRight size={15} />
    </Link>
  );
}
export default function DashboardPage() {
  const [interval, change] = useState("monthly"),
    [field, choose] = useState("count"),
    [compare, setCompare] = useState(false),
    [growthInfo, showGrowth] = useState(false),
    [range, select] = useState(0);
  const { sources } = useSaved();
  const anchor = sources.data?.last_successful_sync;
  const start = range && anchor ? new Date(anchor) : null;
  if (start) {
    if (range === 6) start.setUTCMonth(start.getUTCMonth() - 5, 1);
    else start.setUTCDate(start.getUTCDate() - range + 1);
  }
  const params = {
    start_date: start?.toISOString().slice(0, 10),
    end_date:
      range && anchor ? new Date(anchor).toISOString().slice(0, 10) : null,
  };
  const overall = useData(endpoint("analytics/overview", params));
  const trends = useData(endpoint("analytics/trends", { ...params, interval }));
  const skills = useData(endpoint("analytics/skills", { ...params, limit: 5 }));
  const locations = useData(
    endpoint("analytics/locations", { ...params, limit: 5 }),
  );
  const recent = useData(endpoint("jobs/library", { page_size: 5, ...params }));
  const data = overall.data;
  const rows = trends.data?.breakdown || [];
  const topSkill = skills.data?.distribution[0];
  const growth = data?.job_growth_percent;
  const shown = rows.slice(
    interval === "daily" ? -24 : interval === "weekly" ? -12 : -6,
  );
  const [, label, , , color] = metrics.find((m) => m[0] === field);
  return (
    <div className="dashboard">
      <Header
        title="Market overview"
        subtitle={
          <>
            {data?.countries?.length === 1 &&
            /^[A-Z]{2}$/.test(data.countries[0])
              ? new Intl.DisplayNames(["en"], { type: "region" }).of(
                  data.countries[0],
                )
              : "All markets"}
            {data && (
              <>
                <span className="sep">·</span>
                <Link to={withParams("/analytics/skills", params)}>
                  {count(data.total_skills)} skills
                </Link>
                <span className="sep">·</span>
                <Link to={withParams("/analytics/locations", params)}>
                  {count(data.total_locations)} locations
                </Link>
              </>
            )}
            <span className="sep">·</span>
            {anchor ? "Updated " + formatDate(anchor) : "Stored job listings"}
          </>
        }
      >
        <label className="picker">
          <CalendarDays />
          <select
            aria-label="Posting date range"
            value={range}
            onChange={(e) => select(Number(e.target.value))}
          >
            <option value={0}>All time</option>
            {[30, 90, 6, 365].map((n) => (
              <option key={n} value={n} disabled={!anchor}>
                Last {n} {n === 6 ? "months" : "days"}
              </option>
            ))}
          </select>
          <ChevronDown />
        </label>
        <button
          className="primary"
          onClick={() => exportCSV(rows)}
          disabled={!rows.length}
        >
          <Download />
          Export CSV
        </button>
      </Header>
      <Notice {...overall} />
      <Notice {...sources} />
      <section className="metrics" aria-label="Market totals">
        {metrics.slice(0, 2).map(([key, title, prop, Icon, tone]) => (
          <button
            key={key}
            aria-pressed={field === key}
            onClick={() => choose(key)}
            className={"metric " + tone}
          >
            <span className="metric-head">
              <i>
                <Icon size={18} />
              </i>
              {title}
            </span>
            <div>
              <strong>{count(data?.[prop])}</strong>
              <Sparkline values={shown.slice(-12).map((r) => r[key])} />
            </div>
          </button>
        ))}
        <Link
          className="metric top-skill"
          to={
            topSkill
              ? withParams("/jobs", { ...params, skill: topSkill.skill })
              : withParams("/analytics/skills", params)
          }
        >
          <span className="metric-head">
            <i>
              <Star size={18} fill="currentColor" />
            </i>
            Top skill
          </span>
          <div>
            <strong>{topSkill?.skill || "—"}</strong>
          </div>
        </Link>
        <button
          className="metric growth"
          aria-expanded={growthInfo}
          aria-controls="growth-info"
          onClick={() => showGrowth(!growthInfo)}
        >
          <span className="metric-head">
            <i>
              <TrendingUp size={18} />
            </i>
            Job growth <Info size={15} />
          </span>
          <div>
            <strong>
              {growth == null
                ? data
                  ? "More history needed"
                  : "—"
                : (growth > 0 ? "+" : "") + count(growth) + "%"}
            </strong>
          </div>
        </button>
      </section>
      <div className="growth-info" id="growth-info" hidden={!growthInfo}>
        Job growth compares the number of openings across repeated collections.
        {growth == null &&
          " We need more comparable collections to measure it."}{" "}
        The trends chart groups current listings by posting date.
      </div>
      <div className="insights">
        <Panel
          className={"trends " + color}
          title={
            <>
              <ChartSpline size={19} />
              {field === "count" ? "Job trends" : label + " by posting date"}
            </>
          }
          action={
            <div className="segmented">
              {["daily", "weekly", "monthly"].map((opt) => (
                <button
                  key={opt}
                  aria-pressed={opt === interval}
                  onClick={() => change(opt)}
                >
                  {opt}
                </button>
              ))}
            </div>
          }
        >
          <div className="legend">
            <select
              aria-label="Trend metric"
              value={field}
              onChange={(e) => choose(e.target.value)}
            >
              {metrics.map(([key, title, prop]) => (
                <option key={key} value={key}>
                  {title} ({count(data?.[prop])})
                </option>
              ))}
            </select>
            {field === "count" && (
              <button
                onClick={() => setCompare(!compare)}
                aria-pressed={compare}
              >
                <i>{compare && <Check size={10} />}</i>Compare companies
              </button>
            )}
          </div>
          <State query={trends}>
            {() => (
              <Chart
                rows={shown}
                interval={interval}
                field={field}
                label={label}
                comparison={compare && field === "count"}
              />
            )}
          </State>
          {shown.length > 0 && (
            <small className="footnote">
              Latest {shown.length} observed{" "}
              {interval === "daily"
                ? "days"
                : interval === "weekly"
                  ? "weeks"
                  : "months"}{" "}
              · Gaps omitted
            </small>
          )}
        </Panel>
        <Panel
          className="skill-preview"
          title={
            <>
              <Trophy size={18} />
              Top demanded skills
            </>
          }
          action={<More to={withParams("/analytics/skills", params)} />}
        >
          <State query={skills}>
            {(s) => (
              <>
                <p className="muted">
                  Share of {count(s.metadata.sample_size)} listings
                </p>
                <Bars
                  params={params}
                  items={s.distribution}
                  total={s.metadata.sample_size}
                />
              </>
            )}
          </State>
        </Panel>
        <SalaryPreview params={params} />
        <DemandPreview />
        <Assistant compact />
      </div>
      <div className="overview-grid">
        <Panel
          title={
            <>
              <BriefcaseBusiness size={18} />
              Latest jobs
            </>
          }
          action={<More to={withParams("/jobs", params)} />}
          className="latest"
        >
          <State query={recent}>
            {(r) => <JobList jobs={r.jobs} compact />}
          </State>
        </Panel>
        <Panel
          title={
            <>
              <MapPin size={18} />
              Top locations
            </>
          }
          action={<More to={withParams("/analytics/locations", params)} />}
        >
          <State query={locations}>
            {(r) => <Bars params={params} locations items={r.distribution} />}
          </State>
        </Panel>
      </div>
      <p className="footnote coverage">
        {data &&
          count(data.jobs_with_skill_data) +
            " of " +
            count(data.total_jobs) +
            " jobs have skill evidence. " +
            count(data.snippet_jobs) +
            " descriptions are excerpts. Counts reflect this sample only."}
      </p>
    </div>
  );
}
