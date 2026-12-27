import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  ChartColumnIncreasing,
  IndianRupee,
} from "lucide-react";
import {
  count,
  Empty,
  endpoint,
  formatDate,
  Panel,
  sourceName,
  State,
  useData,
  withParams,
} from "./Shared";

function money(value, currency) {
  if (currency === "INR" && value >= 100000)
    return "₹" + count(value / 100000) + "L";
  if (!/^[A-Z]{3}$/.test(currency)) return count(value) + " " + currency;
  return new Intl.NumberFormat("en-GB", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(value);
}

export function SalaryPreview({ params }) {
  const salaries = useData(endpoint("analytics/salaries", params));
  return (
    <Panel
      className="salary-preview"
      title={
        <>
          <IndianRupee size={18} />
          Salary insights
        </>
      }
      action={
        <Link className="textlink" to={withParams("/analytics/salary", params)}>
          View details <ArrowRight size={15} />
        </Link>
      }
    >
      <State query={salaries}>
        {({ verified_summary: summary, groups, metadata }) => {
          if (!summary)
            return (
              <Empty>No comparable reported salaries in this range.</Empty>
            );
          const {
            currency,
            salary_period: period,

            valid_salary_records: size,
          } = summary;
          const group = groups.find(
            (g) =>
              g.is_predicted === false &&
              g.currency === currency &&
              g.salary_period === period,
          );
          const median =
            summary.median_salary ?? group?.median_representative_salary;
          if (median == null)
            return <Empty>No reported median for this selection.</Empty>;
          const quartiles = [
            group?.representative_salary_q1,
            group?.median_representative_salary,
            group?.representative_salary_q3,
          ];
          return (
            <div className="salary-body">
              <div>
                <strong title={count(median) + " " + currency}>
                  {money(median, currency)}
                </strong>
                <p>
                  {period === "year"
                    ? "Median annual salary"
                    : "Median pay per " + period}
                </p>
                <small className="footnote">
                  {count(size)} reported {size === 1 ? "salary" : "salaries"}
                  {metadata?.sample_size > 0 &&
                    " · " +
                      Math.round((1000 * size) / metadata.sample_size) / 10 +
                      "% coverage"}
                </small>
              </div>
              {quartiles.every(Number.isFinite) && (
                <div
                  className="pay-bars"
                  role="group"
                  aria-label="Reported salary percentiles"
                >
                  {quartiles.map((v, i) => (
                    <div key={i}>
                      <b>{money(v, currency)}</b>
                      <i
                        style={{ height: (v / Math.max(...quartiles, 1)) * 70 }}
                      />
                      <span>{["25th", "Median", "75th"][i]}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        }}
      </State>
    </Panel>
  );
}

function Comparison({ results, frequency, feeds }) {
  const predicted = results.some((r) => r.forecast.length);
  const series = results.map((r) => (predicted ? r.forecast : r.historical));
  const periods = [...new Set(series.flat().map((p) => p.period))].sort();
  // Keep missing observations blank. Never plot estimates alongside actuals.
  const shown = predicted ? periods.slice(0, 6) : periods.slice(-6);
  const share =
    !predicted && series.flat().some((p) => p.share_percent != null);
  const key = predicted
    ? "predicted_job_count"
    : share
      ? "share_percent"
      : "observed_job_count";
  const rows = shown.map((period) => ({
    period,
    values: series.map(
      (points) => points.find((p) => p.period === period)?.[key],
    ),
  }));
  const peak = Math.max(
    1,
    ...rows.flatMap((row) => row.values).filter(Number.isFinite),
  );
  const step = 10 ** Math.floor(Math.log10(peak));
  const max = Math.ceil(peak / step) * step;
  if (!rows.length)
    return <Empty>No dated observations for these skills.</Empty>;
  const monthly = frequency === "monthly";
  const cluster =
    !predicted &&
    feeds.find(
      (feed) =>
        feed.peak_count > 1 &&
        feed.peak_count > feed.dated_count / 2 &&
        shown.some((period) => {
          if (monthly) return period.slice(0, 7) === feed.peak_date.slice(0, 7);
          const days =
            (Date.parse(feed.peak_date) - Date.parse(period)) / 86400000;
          return days >= 0 && days < 7;
        }),
    );
  const label = predicted ? "Forecast" : "Observed";
  const missing = results.filter((_, i) => !series[i].length);
  return (
    <>
      <div
        className="demand-bars"
        role="group"
        aria-label={label + " skill mentions"}
      >
        <div className="demand-scale" aria-hidden="true">
          <span>{count(max)}</span>
          <span>{max % 2 === 0 ? count(max / 2) : ""}</span>
          <span>0</span>
        </div>
        {rows.map(({ period, values }) => {
          const detail = results.map(
            (r, i) => r.skill + " · " + count(values[i]) + (share ? "%" : ""),
          );
          return (
            <div
              className="demand-period"
              key={period}
              tabIndex={0}
              aria-label={[formatDate(period), ...detail].join(", ")}
              role="group"
            >
              <div className="columns">
                {values.map((v, i) => (
                  <i
                    key={i}
                    style={{ height: v == null ? 0 : (v / max) * 100 + "%" }}
                  />
                ))}
              </div>
              <span>
                {monthly
                  ? new Date(period).toLocaleDateString("en-GB", {
                      month: "short",
                      timeZone: "UTC",
                    })
                  : formatDate(period, false)}
              </span>
              <div className="tooltip" aria-hidden="true">
                {formatDate(period)}
                {detail.map((line) => (
                  <b key={line}>{line}</b>
                ))}
              </div>
            </div>
          );
        })}
      </div>
      <small className="footnote">
        {label} {share ? "share of postings (%)" : "listings"} · Publication
        dates
        {!predicted &&
          (results.every((r) => r.status === "insufficient_history")
            ? " · Forecasts need " +
              results[0].required_observations +
              " consecutive " +
              (monthly ? "months" : "weeks") +
              "."
            : " · No trained estimates yet.")}
        {missing.length > 0 &&
          " No " +
            label.toLowerCase() +
            " data for " +
            missing.map((r) => r.skill).join(", ") +
            "."}
      </small>
      {cluster && (
        <small className="footnote">
          {count(cluster.peak_count)} {sourceName(cluster.source)} postings in
          this sample share {formatDate(cluster.peak_date)}. Read small samples
          with care.
        </small>
      )}
    </>
  );
}

function useDemand(skill, frequency, params) {
  return useData(
    skill
      ? endpoint("forecasts/skills/" + skill, {
          frequency,
          role: params.role,
          location: params.location,
        })
      : null,
  );
}

export function DemandPreview({ feeds = [], params = {} }) {
  const catalog = useData(endpoint("skills", { limit: 100 }));
  const [frequency, change] = useState("monthly");
  const [selected, setSelected] = useState([]);
  const ids = selected.length
    ? selected
    : catalog.data?.slice(0, 2).map((s) => String(s.skill_id)) || [];
  const first = useDemand(ids[0], frequency, params);
  const second = useDemand(ids[1], frequency, params);
  function scope(result) {
    if (!params.start_date) return result;
    return {
      ...result,
      forecast: [],
      historical: result.historical.filter(
        (r) => r.period >= params.start_date && r.period <= params.end_date,
      ),
    };
  }
  return (
    <Panel
      className="demand-preview"
      title={
        <Link
          to={withParams("/forecast", {
            skill: ids[0],
            frequency,
            role: params.role,
            location: params.location,
          })}
        >
          <ChartColumnIncreasing size={18} />
          Demand forecasting <ArrowUpRight size={14} />
        </Link>
      }
      action={
        <select
          aria-label="Demand frequency"
          value={frequency}
          onChange={(e) => change(e.target.value)}
        >
          <option value="monthly">Monthly</option>
          <option value="weekly">Weekly</option>
        </select>
      }
    >
      <State query={catalog} empty="No skills have dated evidence yet.">
        {(skills) => (
          <>
            <div className="demand-selectors">
              {ids.map((id, i) => (
                <label key={i}>
                  <i />
                  <select
                    aria-label={"Demand skill " + (i + 1)}
                    title={skills.find((s) => String(s.skill_id) === id)?.skill}
                    value={id}
                    onChange={(e) => {
                      const next = [...ids];
                      const other = ids.indexOf(e.target.value);
                      if (other !== -1) next[other] = id;
                      next[i] = e.target.value;
                      setSelected(next);
                    }}
                  >
                    {skills.map((s) => (
                      <option key={s.skill_id} value={s.skill_id}>
                        {s.skill}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <State query={first}>
              {(a) =>
                ids.length === 1 ? (
                  <Comparison
                    results={[scope(a)]}
                    frequency={frequency}
                    feeds={feeds}
                  />
                ) : (
                  <State query={second}>
                    {(b) => (
                      <Comparison
                        results={[scope(a), scope(b)]}
                        frequency={frequency}
                        feeds={feeds}
                      />
                    )}
                  </State>
                )
              }
            </State>
          </>
        )}
      </State>
    </Panel>
  );
}
