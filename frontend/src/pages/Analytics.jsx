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
export function Analytics({ kind }) {
  const [params] = useSearchParams();
  const [filters, set] = useState(() => ({
      start_date: params.get("start_date"),
      end_date: params.get("end_date"),
    })),
    [category, change] = useState("skills");
  const path = { skills: category, locations: "locations", salary: "salaries" }[
    kind
  ];
  const title = {
    skills: "Skill demand",
    salary: "Salary insights",
    locations: "Locations",
  }[kind];
  const result = useData(
    endpoint("analytics/" + path, { ...filters, limit: 50 }),
  );
  const [showAll, expand] = useState(false);
  return (
    <>
      <Header
        title={title}
        subtitle="Explore stored job postings by role, location and posting date."
      />
      <Panel>
        <form
          className="filters"
          onReset={() => set({})}
          onSubmit={(e) => {
            e.preventDefault();
            set(Object.fromEntries(new FormData(e.currentTarget)));
          }}
        >
          <input
            name="role"
            placeholder="Job title"
            aria-label="Job title"
            maxLength={200}
          />
          <input
            name="location"
            placeholder="Location"
            aria-label="Location"
            maxLength={160}
          />
          <select name="experience_level" aria-label="Experience level">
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
      </Panel>
      <Panel
        title={title}
        action={
          kind === "skills" && (
            <select
              aria-label="Skill category"
              value={category}
              onChange={(e) => change(e.target.value)}
            >
              <option value="skills">All skills</option>
              <option value="programming-languages">
                Programming languages
              </option>
            </select>
          )
        }
      >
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
                <Salary data={d} />
              ) : (
                <>
                  {kind === "skills" && (
                    <p>
                      {d.jobs_with_skill_data} listings have skill mentions.
                      Some are based on titles or excerpts.
                    </p>
                  )}
                  <Bars
                    params={{
                      start_date: filters.start_date,
                      end_date: filters.end_date,
                    }}
                    locations={kind === "locations"}
                    items={d.distribution.slice(0, showAll ? 50 : 12)}
                  />
                  {d.distribution.length > 12 && (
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
    skill ? endpoint("forecasts/skills/" + skill, { frequency }) : null,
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
                      disabled={training.busy || horizon < 1 || horizon > 52}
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
                        result.historical.length,
                        result.required_observations,
                      )}
                      max={result.required_observations}
                      aria-label="Observation coverage"
                    />
                    <p>{result.limitation}</p>
                    <h2>Observed listings</h2>
                    <p>
                      Latest available periods, with gaps omitted. Each point is
                      one observed period.
                    </p>
                    <Chart
                      interval={frequency}
                      rows={result.historical.slice(-24)}
                      field="observed_job_count"
                    />
                    {result.forecast.length > 0 && (
                      <div className="purple">
                        <h2>Predictions · {result.selected_model}</h2>
                        <p>
                          Trained through {formatDate(result.training_through)}
                        </p>
                        <Chart
                          rows={result.forecast}
                          interval={frequency}
                          field="predicted_job_count"
                          label="Estimated listings"
                        />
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
  const profile = useData(endpoint("auth/me/profile"));
  const [report, set] = useState({});
  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    set({ busy: true });
    try {
      const { data } = await api.post(endpoint("skills/gap"), {
        target_role: form.get("role").trim(),
        existing_skills: form
          .get("skills")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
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
        <Link className="secondary" to="/profile">
          Edit profile
        </Link>
      </Header>
      <Panel>
        <State query={profile}>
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
              <label>
                Existing skills, separated by commas
                <input
                  name="skills"
                  defaultValue={p.skills.join(", ")}
                  placeholder="e.g. Python, Excel"
                />
              </label>
              <button disabled={report.busy} className="primary">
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
                      to={"/jobs?skill=" + encodeURIComponent(s.skill)}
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
