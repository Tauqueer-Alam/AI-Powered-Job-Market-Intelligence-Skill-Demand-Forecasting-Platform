import { useState } from "react";
import {
  ArrowRight,
  BriefcaseBusiness,
  Building2,
  MapPin,
  Layers3,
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
  formatDate,
  Header,
  Notice,
  count,
  State,
  Panel,
} from "../components/Shared";
import { JobList } from "./Jobs";
import { useSaved } from "../components/AppShell";
const metrics = [
  ["count", "Job listings", "total_jobs", BriefcaseBusiness, "green"],
  ["companies", "Companies", "total_companies", Building2, "blue"],
  ["skills", "Unique skills", "total_skills", Layers3, "purple"],
  ["locations", "Locations", "total_locations", MapPin, "orange"],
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
  const [interval, change] = useState("daily"),
    [field, choose] = useState("count"),
    [compare, setCompare] = useState(false),
    [range, select] = useState(0);
  const { sources } = useSaved();
  const anchor = sources.data?.last_successful_sync;
  const since =
    range && anchor
      ? new Date(new Date(anchor).getTime() - (range - 1) * 86400000)
          .toISOString()
          .slice(0, 10)
      : null;
  const params = {
    start_date: since,
    end_date:
      range && anchor ? new Date(anchor).toISOString().slice(0, 10) : null,
  };
  const overall = useData(endpoint("analytics/overview", params));
  const trends = useData(endpoint("analytics/trends", { ...params, interval }));
  const skills = useData(endpoint("analytics/skills", { ...params, limit: 6 }));
  const locations = useData(
    endpoint("analytics/locations", { ...params, limit: 5 }),
  );
  const recent = useData(endpoint("jobs/library", { page_size: 5, ...params }));
  const data = overall.data;
  const rows = trends.data?.breakdown || [];
  const shown = rows.slice(interval === "daily" ? -24 : -12);
  const [, label, , , color] = metrics.find((m) => m[0] === field);
  return (
    <>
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
            {[30, 90, 365].map((n) => (
              <option key={n} value={n} disabled={!anchor}>
                Last {n} days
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
        {metrics.map(([key, title, prop, Icon, tone]) => (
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
      </section>
      <div className="overview-grid">
        <Panel
          className={"trends " + color}
          title={
            field === "count"
              ? "Job posting trends"
              : label + " by posting date"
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
            <span>
              <i />
              {label}
            </span>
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
        <Panel title="Top skills" action={<More to="/analytics/skills" />}>
          <State query={skills}>
            {(s) => (
              <>
                <p className="muted">Listings mentioning each skill</p>
                <Bars params={params} items={s.distribution} />
              </>
            )}
          </State>
        </Panel>
        <Panel
          title="Latest jobs"
          action={<More to="/jobs" />}
          className="latest"
        >
          <State query={recent}>
            {(r) => <JobList jobs={r.jobs} compact />}
          </State>
        </Panel>
        <Panel
          title="Top locations"
          action={<More to="/analytics/locations" />}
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
    </>
  );
}
