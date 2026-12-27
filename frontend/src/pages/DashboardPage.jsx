import { useState } from "react";
import {
  ArrowRight,
  BriefcaseBusiness,
  Building2,
  MapPin,
  Trophy,
  Star,
  TrendingUp,
  TrendingDown,
  Minus,
  ChartColumn,
  ChartLine,
  ChartSpline,
  Info,
  CalendarDays,
  Download,
  ChevronDown,
  Check,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Bars, Sparkline } from "../components/Charts";
import SkillFilters from "../components/SkillFilters";
import { PostingTrends, postingWindow } from "../components/PostingTrends";
import {
  sourceName,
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
import {
  Coverage,
  CategoryOptions,
  Growth,
  RankingPicker,
} from "../components/Evidence";
import "./dashboard.css";
const metrics = [
  ["count", "Job listings", "total_jobs", BriefcaseBusiness, "green"],
  ["companies", "Companies", "total_companies", Building2, "blue"],
  ["skills", "Unique skills", "total_skills", null, "purple"],
  ["locations", "Locations", "total_locations", null, "orange"],
];
function growthWindow(asOf) {
  const end = new Date(asOf);
  const start = new Date(end);
  start.setUTCDate(end.getUTCDate() - 7);
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).formatRange(start, end);
}
function exportCSV(rows, source, through) {
  const provider = sourceName(source).replace(/[^a-zA-Z0-9 _]/g, "");
  const lines = [
    "Period,Listings,Companies,Skills,Locations,Source,Through",
    ...rows.map((r) =>
      [
        r.period,
        r.count,
        r.companies,
        r.skills,
        r.locations,
        provider,
        through,
      ].join(","),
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
    [chartChoices, setChartChoices] = useState({}),
    [selectedSource, setSource] = useState(null),
    [growthInfo, showGrowth] = useState(false),
    [global, setGlobal] = useState({}),
    [ranking, setRanking] = useState("demand"),
    [skillCategory, setSkillCategory] = useState("Technical Skills"),
    [skillFilters, setSkillFilters] = useState({}),
    [range, select] = useState(0);
  const { sources } = useSaved();
  const anchor = sources.data?.last_successful_sync;
  const start = range && anchor ? new Date(anchor) : null;
  if (start) {
    if (range === 6) start.setUTCMonth(start.getUTCMonth() - 5, 1);
    else start.setUTCDate(start.getUTCDate() - range + 1);
  }
  const params = {
    ...global,
    start_date: start?.toISOString().slice(0, 10),
    end_date:
      range && anchor ? new Date(anchor).toISOString().slice(0, 10) : null,
  };
  const overall = useData(endpoint("analytics/overview", params));
  const trends = useData(
    endpoint("analytics/trends", {
      ...params,
      interval,
      include_sources: true,
    }),
  );
  const skillParams = { ...params, ...skillFilters };
  const skills = useData(
    endpoint("analytics/skills", {
      ...skillParams,
      category: skillCategory,
      limit: 5,
    }),
  );
  const locations = useData(
    endpoint("analytics/locations", { ...params, limit: 5 }),
  );
  const recent = useData(endpoint("jobs/library", { page_size: 5, ...params }));
  const data = overall.data;
  const feeds = trends.data?.sources || [];
  const providers = sources.data?.providers || [];
  const names = [
    ...new Set([
      ...providers
        .map((p) => p.provider)
        .filter((name) => ["greenhouse", "ashby"].includes(name)),
      ...feeds.map((f) => f.source),
    ]),
  ];
  const source =
    selectedSource ?? (names.includes("greenhouse") ? "greenhouse" : "");
  const selected = feeds.find((f) => f.source === source);
  const rows = (source ? selected?.breakdown : trends.data?.breakdown) || [];
  const sync =
    providers.find((p) => p.provider === source)?.last_successful_sync ||
    anchor;
  const through = [sync?.slice(0, 10), params.end_date]
    .filter(Boolean)
    .sort()[0];
  const shown = postingWindow(rows, interval, params.start_date, through);
  const comparing = compare && field === "count";
  const chartKey = comparing ? interval + "-comparison" : interval;
  const chartType =
    chartChoices[chartKey] ??
    (comparing || interval !== "monthly" ? "line" : "bar");
  const topSkill = skills.data?.distribution[0];
  const growth = data?.job_growth_percent;
  const [GrowthIcon, growthTone] =
    growth < 0
      ? [TrendingDown, " falling"]
      : growth > 0
        ? [TrendingUp, " rising"]
        : [growth === 0 ? Minus : ChartSpline, ""];
  let growthLabel = "—";
  if (growth != null)
    growthLabel = (growth > 0 ? "+" : "") + count(growth) + "%";
  else if (data)
    growthLabel =
      global.role || global.location
        ? "Unfiltered only"
        : range
          ? "All time only"
          : "Awaiting comparison";
  const week =
    growth != null && data.growth_as_of
      ? growthWindow(data.growth_as_of)
      : null;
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
            onChange={(e) => {
              select(Number(e.target.value));
              setSkillFilters(({ start_date, end_date, ...rest }) => rest);
            }}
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
          onClick={() => exportCSV(rows, source, through)}
          title={"Export posting dates for " + sourceName(source)}
          disabled={!rows.length}
        >
          <Download />
          Export CSV
        </button>
      </Header>
      <form
        className="scope-filters"
        onSubmit={(e) => {
          e.preventDefault();
          const inputs = new FormData(e.currentTarget);
          setGlobal({
            role: inputs.get("role").trim(),
            location: inputs.get("location").trim(),
          });
          setSkillFilters({});
        }}
        onReset={() => {
          setGlobal({});
          setSkillFilters({});
          select(0);
        }}
      >
        <input
          name="role"
          aria-label="Overview role"
          maxLength={200}
          placeholder="All job titles"
        />
        <input
          name="location"
          aria-label="Overview location"
          maxLength={160}
          placeholder="All locations"
        />
        <button className="secondary">Apply to overview</button>
        <button type="reset" className="textlink">
          Reset overview
        </button>
      </form>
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
              {source ? (
                <small className="footnote" aria-hidden="true">
                  All sources
                </small>
              ) : (
                <Sparkline values={shown.slice(-12).map((r) => r[key])} />
              )}
            </div>
          </button>
        ))}
        <Link
          className="metric top-skill"
          to={
            topSkill
              ? withParams("/jobs", { ...skillParams, skill: topSkill.skill })
              : withParams("/analytics/skills", skillParams)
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
          className={"metric growth" + growthTone}
          aria-expanded={growthInfo}
          aria-controls="growth-info"
          onClick={() => showGrowth(!growthInfo)}
        >
          <span className="metric-head">
            <i>
              <GrowthIcon size={18} />
            </i>
            Job growth <Info size={15} />
          </span>
          <div className="growth-value">
            <strong>{growthLabel}</strong>
            {week && (
              <small>
                {week}
                <span>
                  {count(data.growth_boards)} Greenhouse{" "}
                  {data.growth_boards === 1 ? "board" : "boards"}
                </span>
              </small>
            )}
          </div>
        </button>
      </section>
      <div className="growth-info" id="growth-info" hidden={!growthInfo}>
        Job growth compares repeated collections from the same Greenhouse
        employer boards seven days apart.{" "}
        {range || global.role || global.location ? (
          "Clear overview filters to see the latest weekly comparison."
        ) : growth == null ? (
          <>
            {data?.growth_as_of && (
              <>Latest check on {formatDate(data.growth_as_of)}. </>
            )}
            A percentage needs two checks with at least one opening in the
            earlier sample.
          </>
        ) : (
          <>
            {week && <>The latest comparable week was {week}. </>}
            Openings went from {count(data.growth_previous)} to{" "}
            {count(data.growth_current)}.
          </>
        )}{" "}
        Job trends group collected listings by their posting dates.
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
              aria-label="Posting source"
              value={source}
              onChange={(e) => setSource(e.target.value)}
            >
              <option value="">
                Publication dates (
                {count(trends.data?.metadata?.dated_sample_size)})
              </option>
              {names.map((name) => (
                <option key={name} value={name}>
                  {sourceName(name)} (
                  {count(
                    feeds.find((f) => f.source === name)?.dated_count ?? 0,
                  )}
                  )
                </option>
              ))}
            </select>
            <select
              aria-label="Trend metric"
              value={field}
              onChange={(e) => choose(e.target.value)}
            >
              {metrics.map(([key, title]) => (
                <option key={key} value={key}>
                  {title}
                </option>
              ))}
            </select>
            <div className="trend-options">
              {field === "count" && (
                <button
                  className="compare-companies"
                  onClick={() => setCompare(!compare)}
                  aria-pressed={compare}
                >
                  <i>{compare && <Check size={10} />}</i>Compare companies
                </button>
              )}
              <div
                className="segmented chart-switch"
                role="group"
                aria-label="Chart type"
              >
                {[
                  ["bar", "Bar", ChartColumn],
                  ["line", "Line", ChartLine],
                ].map(([type, name, Icon]) => (
                  <button
                    key={type}
                    aria-label={name + " chart"}
                    aria-pressed={chartType === type}
                    onClick={() =>
                      setChartChoices((choices) => ({
                        ...choices,
                        [chartKey]: type,
                      }))
                    }
                  >
                    <Icon size={14} aria-hidden="true" />
                    {name}
                  </button>
                ))}
              </div>
            </div>
          </div>
          <State query={trends}>
            {() => (
              <PostingTrends
                rows={shown}
                interval={interval}
                field={field}
                label={label}
                chartType={chartType}
                comparison={comparing}
                source={source}
                feeds={feeds}
                through={through}
              />
            )}
          </State>
        </Panel>
        <Panel
          className="skill-preview"
          title={
            <>
              <Trophy size={18} />
              Top demanded skills
            </>
          }
          action={<More to={withParams("/analytics/skills", skillParams)} />}
        >
          <SkillFilters
            key={JSON.stringify(params)}
            category={skillCategory}
            onCategory={setSkillCategory}
            filters={skillParams}
            dates={params}
            onApply={setSkillFilters}
          />
          <div className="rank-controls">
            <select
              aria-label="Detailed skill category"
              value={skillCategory}
              onChange={(e) => setSkillCategory(e.target.value)}
            >
              <option value="">All categories</option>
              <option value="Technical Skills">All technical</option>
              <option value="Soft Skills">Soft skills</option>
              <CategoryOptions />
            </select>
            <RankingPicker value={ranking} change={setRanking} />
          </div>
          {ranking !== "demand" ? (
            <Growth
              params={skillParams}
              category={skillCategory}
              ranking={ranking}
              limit={5}
            />
          ) : (
            <State query={skills}>
              {(s) => (
                <>
                  <p className="skill-sample" aria-live="polite">
                    Share of {count(s.metadata.sample_size)} matching{" "}
                    {s.metadata.sample_size === 1 ? "listing" : "listings"}
                  </p>
                  <Bars
                    params={skillParams}
                    items={s.distribution}
                    total={s.metadata.sample_size}
                  />
                </>
              )}
            </State>
          )}
        </Panel>
        <SalaryPreview params={params} />
        <DemandPreview params={params} feeds={range ? [] : feeds} />
        <Assistant compact />
        <Coverage sources={sources} />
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
