import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { api, message } from "../api/client";
import {
  useData,
  Header,
  State,
  Panel,
  Empty,
  Notice,
  formatDate,
  count,
  endpoint,
} from "../components/Shared";
import { Bars, Chart } from "../components/Charts";
import {
  ObservedDemand,
  CategoryOptions,
  RankingPicker,
  Growth,
  SalaryCompare,
} from "../components/Evidence";
import { Resume, Roadmap } from "../components/Resume";
import { skillGroups } from "../components/SkillFilters";
export function Analytics({ kind }) {
  const [ranking, setRanking] = useState("demand");
  const [params, setParams] = useSearchParams();
  const [error, setError] = useState("");
  const filters = {
    start_date: params.get("start_date"),
    end_date: params.get("end_date"),
    role: params.get("role"),
    location: params.get("location"),
    experience_level: params.get("experience_level"),
  };
  const category = params.get("category") || "";
  const path = { skills: "skills", locations: "locations", salary: "salaries" }[
    kind
  ];
  const title = {
    skills: "Skill demand",
    salary: "Salary insights",
    locations: "Locations",
  }[kind];
  const result = useData(
    endpoint("analytics/" + path, {
      ...filters,
      ...(kind === "skills" ? { category, include_all: true } : { limit: 50 }),
    }),
  );
  const [showAll, expand] = useState(false);
  function update(values) {
    setError("");
    setParams(Object.fromEntries(Object.entries(values).filter(([, v]) => v)));
  }
  return (
    <>
      <Header
        title={title}
        subtitle="Explore stored job postings by role, location and posting date."
      />
      <Panel>
        <form
          key={JSON.stringify(filters)}
          className="filters"
          onReset={() => update({})}
          onSubmit={(e) => {
            e.preventDefault();
            const values = Object.fromEntries(new FormData(e.currentTarget));
            if (
              values.start_date &&
              values.end_date &&
              values.start_date > values.end_date
            ) {
              setError("Choose an end date on or after the start date.");
              return;
            }
            update({
              ...values,
              role: values.role.trim(),
              location: values.location.trim(),
              category,
            });
          }}
        >
          <input
            name="role"
            placeholder="Job title"
            aria-label="Job title"
            maxLength={200}
            defaultValue={filters.role || ""}
          />
          <input
            name="location"
            placeholder="Location"
            aria-label="Location"
            maxLength={160}
            defaultValue={filters.location || ""}
          />
          <select
            name="experience_level"
            aria-label="Experience level"
            defaultValue={filters.experience_level || ""}
          >
            <option value="">All levels</option>
            {["entry", "mid", "senior", "lead", "executive", "unspecified"].map(
              (v) => (
                <option key={v}>{v}</option>
              ),
            )}
          </select>
          <label>
            From
            <input
              type="date"
              name="start_date"
              defaultValue={filters.start_date || ""}
            />
          </label>
          <label>
            To
            <input
              type="date"
              name="end_date"
              defaultValue={filters.end_date || ""}
            />
          </label>
          <button className="primary">Apply</button>
          <button type="reset" className="secondary">
            Reset
          </button>
        </form>
        <Notice error={error} />
      </Panel>
      <Panel
        title={title}
        className={kind === "skills" ? "skill-results" : ""}
        action={
          kind === "skills" && (
            <div className="rank-controls">
              <RankingPicker value={ranking} change={setRanking} />
              <select
                aria-label="Skill category"
                value={category}
                onChange={(e) =>
                  update({ ...filters, category: e.target.value })
                }
              >
                {skillGroups.map(({ value }) => (
                  <option key={value} value={value}>
                    {value || "All skills"}
                  </option>
                ))}
                <CategoryOptions />
              </select>
            </div>
          )
        }
      >
        {kind === "skills" && ranking !== "demand" ? (
          <Growth params={filters} ranking={ranking} category={category} />
        ) : (
          <State query={result}>
            {(d) => (
              <>
                <p>
                  {count(d.metadata.sample_size)} matching listings{" "}
                  {d.metadata.observed_start_date &&
                    " · " +
                      formatDate(d.metadata.observed_start_date) +
                      " – " +
                      formatDate(d.metadata.observed_end_date)}
                </p>
                {kind === "salary" ? (
                  <>
                    <Salary data={d} />
                    <SalaryCompare filters={filters} />
                  </>
                ) : (
                  <>
                    {kind === "skills" && (
                      <p>
                        {count(d.distribution.length)} skills ranked by listing
                        count. Each listing counts once per skill. Some mentions
                        come from titles or excerpts.
                      </p>
                    )}
                    <Bars
                      params={filters}
                      locations={kind === "locations"}
                      items={
                        kind === "skills" || showAll
                          ? d.distribution
                          : d.distribution.slice(0, 12)
                      }
                    />
                    {kind === "locations" && d.distribution.length > 12 && (
                      <button
                        className="textlink"
                        onClick={() => expand(!showAll)}
                      >
                        {showAll
                          ? "Show fewer"
                          : "Show all " + d.distribution.length}
                      </button>
                    )}
                  </>
                )}
              </>
            )}
          </State>
        )}
      </Panel>
    </>
  );
}
function Salary({ data }) {
  const groups = data.groups.filter(
    (g) => g.currency !== "Unspecified" && g.salary_period !== "Unspecified",
  );
  const missing =
    data.metadata.sample_size - groups.reduce((n, g) => n + g.sample_count, 0);
  const bands = data.groups.reduce((all, g) => {
    const label =
      g.is_predicted == null
        ? "Source unknown"
        : g.is_predicted
          ? "Estimated"
          : "Reported";
    all[label] = (all[label] || 0) + g.sample_count;
    return all;
  }, {});
  return (
    <>
      {data.verified_summary?.median_salary != null && (
        <div className="pay-head">
          <h2>
            Median{" "}
            {data.verified_summary.salary_period === "year" ? "annual " : ""}
            salary ·{" "}
            {data.verified_summary.currency === "INR" &&
            data.verified_summary.salary_period === "year"
              ? "₹" +
                count(data.verified_summary.median_salary / 100000) +
                " LPA"
              : count(data.verified_summary.median_salary) +
                " " +
                data.verified_summary.currency}
          </h2>
          <p>
            {count(data.verified_summary.valid_salary_records)} comparable
            reports out of {count(data.metadata.sample_size)} postings (
            {Math.round(
              (1000 * data.verified_summary.valid_salary_records) /
                data.metadata.sample_size,
            ) / 10}
            % coverage) · Mean {count(data.verified_summary.average_salary)}{" "}
            {data.verified_summary.currency}
          </p>
        </div>
      )}
      <div className="salary-breakdown">
        {Object.entries(bands).map(([label, n]) => (
          <div key={label}>
            <strong>{n}</strong>
            <span>{label} records</span>
            <progress value={n} max={data.metadata.sample_size} />
          </div>
        ))}
      </div>
      {groups.length ? (
        <div className="table">
          <table>
            <thead>
              <tr>
                {[
                  "Currency / period",
                  "Source",
                  "Sample",
                  "25th percentile",
                  "Median",
                  "75th percentile",
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {groups.map((g, i) => (
                <tr key={i}>
                  <td>
                    {g.currency} / {g.salary_period}
                  </td>
                  <td>
                    {g.is_predicted === null
                      ? "Unknown"
                      : g.is_predicted
                        ? "Estimated"
                        : "Reported"}
                  </td>
                  <td>{g.sample_count}</td>
                  <td>{count(g.representative_salary_q1)}</td>
                  <td>{count(g.median_representative_salary)}</td>
                  <td>{count(g.representative_salary_q3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>No comparable pay data in this sample.</Empty>
      )}
      <p>
        {count(missing)} listings lack pay, currency or period information.
        Estimated and reported salaries are shown separately.
      </p>
    </>
  );
}
export function Forecast() {
  const [params] = useSearchParams();
  const scope = { role: params.get("role"), location: params.get("location") };
  const [measure, measureBy] = useState("share_percent");
  const catalog = useData(endpoint("skills", { limit: 100 })),
    [chosen, select] = useState(""),
    [frequency, change] = useState(
      params.get("frequency") === "weekly" ? "weekly" : "monthly",
    );
  const skill =
    chosen ||
    catalog.data?.find((s) => String(s.skill_id) === params.get("skill"))
      ?.skill_id ||
    catalog.data?.[0]?.skill_id;
  const response = useData(
    skill
      ? endpoint("forecasts/skills/" + skill, { frequency, ...scope })
      : null,
  );
  const { user } = useAuth(),
    [training, setTraining] = useState({}),
    [horizon, setHorizon] = useState(3);
  async function train() {
    setTraining({ busy: true });
    try {
      const { data } = await api.post(
        endpoint("forecasts/skills/" + skill + "/train", {
          frequency,
          horizon,
          ...scope,
        }),
        null,
        { timeout: 180000 },
      );
      setTraining({ note: data.limitation });
      response.retry();
    } catch (e) {
      setTraining({ error: message(e) });
    }
  }
  return (
    <>
      <Header
        title="Demand forecasts"
        subtitle="Compare historical skill mentions with available model estimates."
      />
      <Panel>
        <State query={catalog} empty="No skills have dated evidence yet.">
          {(skills) => (
            <>
              <div className="filters">
                <label>
                  Skill
                  <select
                    disabled={training.busy}
                    value={skill}
                    onChange={(e) => {
                      select(e.target.value);
                      setTraining({});
                    }}
                  >
                    {skills.map((s) => (
                      <option value={s.skill_id} key={s.skill_id}>
                        {s.skill}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Frequency
                  <select
                    value={frequency}
                    disabled={training.busy}
                    onChange={(e) => {
                      change(e.target.value);
                      setTraining({});
                    }}
                  >
                    <option value="monthly">Monthly</option>
                    <option value="weekly">Weekly</option>
                  </select>
                </label>
                <label>
                  Measure
                  <select
                    value={measure}
                    onChange={(e) => measureBy(e.target.value)}
                  >
                    <option value="share_percent">Share of postings (%)</option>
                    <option value="observed_job_count">Listing count</option>
                  </select>
                </label>
                {user?.role === "admin" && (
                  <>
                    <label>
                      Periods
                      <input
                        type="number"
                        min="1"
                        max="52"
                        disabled={training.busy}
                        value={horizon}
                        onChange={(e) => setHorizon(e.target.value)}
                      />
                    </label>
                    <button
                      disabled={
                        response.data?.status === "insufficient_history" ||
                        training.busy ||
                        horizon < 1 ||
                        horizon > 52
                      }
                      className="primary"
                      onClick={train}
                    >
                      {training.busy ? "Training…" : "Train forecast"}
                    </button>
                  </>
                )}
              </div>
              <Notice error={training.error} />
              {training.note && <p>{training.note}</p>}
              <State query={response}>
                {(result) => (
                  <>
                    <div className="split summary">
                      <h2>{result.skill}</h2>
                      <span className="badge">
                        {result.status.replaceAll("_", " ")}
                      </span>
                    </div>
                    <p>
                      {result.historical.length}{" "}
                      {result.historical.length === 1
                        ? "observation"
                        : "observations"}{" "}
                      · {result.required_observations} consecutive periods
                      required
                    </p>
                    <progress
                      value={Math.min(
                        result.eligible_periods ?? 0,
                        result.required_observations,
                      )}
                      max={result.required_observations}
                      aria-label="Observation coverage"
                    />
                    <p>
                      {result.eligible_periods ?? 0} comparable completed
                      periods. {result.limitation}
                    </p>
                    <h2>
                      {measure === "share_percent"
                        ? "Share of postings (%)"
                        : "Observed listings"}
                    </h2>
                    <p>
                      {[scope.role, scope.location].filter(Boolean).join(" · ")}{" "}
                      {scope.role || scope.location ? " · " : ""}
                      Each skill counts once per posting. Only Greenhouse and
                      Ashby publication dates are included. Latest 12 calendar
                      periods, newest first. Stripes mark samples below 20.
                      Partial periods are descriptive only.
                    </p>
                    <ObservedDemand
                      points={result.historical}
                      measure={measure}
                      frequency={frequency}
                    />
                    {result.forecast.length > 0 && (
                      <div className="purple">
                        <h2>Predictions · {result.selected_model}</h2>
                        <p>
                          Trained through {formatDate(result.training_through)}
                        </p>
                        {result.validation_metrics?.selected_test_metrics && (
                          <p>
                            Rolling backtest · Mean absolute error{" "}
                            {count(
                              result.validation_metrics.selected_test_metrics
                                .mae,
                            )}{" "}
                            listings · RMSE{" "}
                            {count(
                              result.validation_metrics.selected_test_metrics
                                .rmse,
                            )}{" "}
                            listings
                          </p>
                        )}
                        <Chart
                          rows={result.forecast}
                          interval={frequency}
                          field="predicted_job_count"
                          label="Estimated listings"
                        />
                        <h3>80% empirical prediction intervals</h3>
                        {result.forecast.map((row) => (
                          <div key={row.period} className="evidence-line">
                            <span>{formatDate(row.period)}</span>
                            <b>
                              {row.predicted_job_count} listings ·{" "}
                              {row.lower_bound == null
                                ? "Too few backtests"
                                : row.lower_bound + " – " + row.upper_bound}
                            </b>
                          </div>
                        ))}
                      </div>
                    )}
                    <details>
                      <summary>View period counts</summary>
                      {[...result.historical, ...result.forecast].map((row) => (
                        <div
                          className="split summary"
                          key={row.period + ("observed_job_count" in row)}
                        >
                          <span>
                            {formatDate(row.period)} ·{" "}
                            {row.observed_job_count != null
                              ? "Observed"
                              : "Predicted"}
                          </span>
                          <b>
                            {row.observed_job_count ?? row.predicted_job_count}
                            {row.total_postings != null &&
                              " of " +
                                row.total_postings +
                                " · " +
                                row.share_percent +
                                "%" +
                                (row.comparable ? "" : " · descriptive only")}
                          </b>
                        </div>
                      ))}
                    </details>
                  </>
                )}
              </State>
            </>
          )}
        </State>
      </Panel>
    </>
  );
}
export function SkillGap() {
  const { user, loading } = useAuth();
  const profile = useData(user ? endpoint("auth/me/profile") : null);
  const [reading, setReading] = useState(false);
  const [report, set] = useState({});
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    set({ busy: true });
    try {
      const { data } = await api.post(
        endpoint(user ? "skills/gap" : "skills/gap/preview"),
        {
          target_role: form.get("role").trim(),
          existing_skills: form
            .get("skills")
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        },
      );
      set({ data });
    } catch (e) {
      set({ error: message(e) });
    }
  }
  const r = report.data;
  return (
    <>
      <Header
        title="Skill gap"
        subtitle="Compare your skills with those mentioned in a target role."
      >
        {user ? (
          <Link className="secondary" to="/profile">
            Edit profile
          </Link>
        ) : (
          <span className="badge">Guest demo</span>
        )}
      </Header>
      <Panel>
        <State
          query={
            user ? profile : { loading, data: { target_role: "", skills: [] } }
          }
        >
          {(p) => (
            <form className="stack" onSubmit={submit}>
              <label>
                Target role
                <input
                  name="role"
                  required
                  minLength={2}
                  maxLength={200}
                  defaultValue={p.target_role}
                  placeholder="e.g. Data analyst"
                />
              </label>
              <Resume onBusy={setReading} />
              <label>
                Existing skills, separated by commas
                <input
                  name="skills"
                  defaultValue={p.skills.join(", ")}
                  placeholder="e.g. Python, Excel"
                />
              </label>
              <button disabled={report.busy || reading} className="primary">
                {report.busy ? "Comparing…" : "Compare skills"}
              </button>
              <Notice error={report.error} />
            </form>
          )}
        </State>
      </Panel>
      {r && (
        <Panel title={r.target_role}>
          <p>
            {r.role_job_sample_size} matching jobs · {r.role_skill_sample_size}{" "}
            with skill evidence
          </p>
          {r.status !== "ok" ? (
            <Empty>
              Too few matching jobs with skill evidence. Try a broader title.
            </Empty>
          ) : (
            <>
              <Roadmap report={r} />
              <h2>Matched skills</h2>
              <div className="tags">
                {r.matched_skills.length
                  ? r.matched_skills.map((s) => <span key={s}>{s}</span>)
                  : "No matches yet"}
              </div>
              <h2>Skills to explore</h2>
              {r.missing_skills.length ? (
                r.missing_skills.map((s) => (
                  <div className="split summary" key={s.skill}>
                    <Link
                      className="textlink"
                      to={
                        "/jobs?role=" +
                        encodeURIComponent(r.target_role) +
                        "&skill=" +
                        encodeURIComponent(s.skill)
                      }
                    >
                      {s.skill}
                    </Link>
                    <span>
                      {Math.round(100 * s.demand_share)}% of skill-bearing jobs
                      · {s.priority} priority
                    </span>
                  </div>
                ))
              ) : (
                <p>All observed skills matched.</p>
              )}
              <p>{r.limitation}</p>
            </>
          )}
        </Panel>
      )}
    </>
  );
}
