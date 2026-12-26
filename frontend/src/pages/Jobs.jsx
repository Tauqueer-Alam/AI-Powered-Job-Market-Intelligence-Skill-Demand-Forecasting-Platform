import { useState, useEffect } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  ArrowLeft,
  ArrowUpRight,
  Search,
  MapPin,
  Bookmark,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useSaved } from "../components/AppShell";
import {
  State,
  Header,
  Panel,
  Source,
  Empty,
  useData,
  formatDate,
  count,
  endpoint,
  safeUrl,
} from "../components/Shared";
function Save({ job }) {
  const { saved, toggle, busy } = useSaved();
  const active = !!saved.data?.some((row) => row.id === job.id);
  return (
    <button
      className={"icon save" + (active ? " checked" : "")}
      title={active ? "Remove from saved" : "Save job"}
      aria-label={(active ? "Unsave " : "Save ") + job.title}
      aria-pressed={active}
      disabled={!!busy || saved.loading}
      onClick={() => toggle(job)}
    >
      <Bookmark fill={active ? "currentColor" : "none"} />
    </button>
  );
}
function Company({ job }) {
  const name = job.company_name || job.source || "Job";
  return (
    <span className={"company tint" + (name.charCodeAt(0) % 5)}>
      {name
        .split(/\s+/)
        .slice(0, 2)
        .map((s) => s[0])
        .join("")
        .toUpperCase()}
    </span>
  );
}
export function JobList({ jobs, compact = false, attribution }) {
  if (!jobs.length) return <Empty>No jobs match this search.</Empty>;
  return (
    <div className={"job-list " + (compact ? "compact" : "")}>
      {jobs.map((job) => (
        <article key={job.id || job.source_job_id} className="job-row">
          <Company job={job} />
          <div className="job-main">
            {job.id ? (
              <Link to={"/jobs/" + job.id}>{job.title}</Link>
            ) : (
              <b>{job.title}</b>
            )}
            <span>
              {job.company_name || "Company undisclosed"} ·{" "}
              {job.location || "Location unknown"}
            </span>
            {!compact && (
              <div className="job-info">
                <Source
                  name={job.source}
                  country={job.country_code}
                  attribution={attribution}
                />
                {job.employment_type && <span>{job.employment_type}</span>}
                {job.last_seen_at && (
                  <span>Last seen {formatDate(job.last_seen_at)}</span>
                )}
              </div>
            )}
            {!job.id && (
              <>
                {job.description && (
                  <p className="job-excerpt">
                    {job.description.slice(0, 360)}
                    {job.description.length > 360 ? "…" : ""}
                  </p>
                )}
                {safeUrl(job.source_url) && (
                  <a
                    className="textlink"
                    href={job.source_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    View vacancy <ArrowUpRight size={14} />
                  </a>
                )}
              </>
            )}
          </div>
          <time dateTime={job.posted_at || undefined}>
            {!compact && job.posted_at && "Posted "}
            {formatDate(job.posted_at, !compact)}
          </time>
          {job.id && <Save job={job} />}
        </article>
      ))}
      {compact && (
        <div className="job-info compact-sources">
          <span>Sources</span>
          {[...new Set(jobs.map((j) => j.source))].map((name) => (
            <Source
              key={name}
              name={name}
              country={jobs.find((j) => j.source === name).country_code}
            />
          ))}
        </div>
      )}
    </div>
  );
}
export function Jobs({ savedOnly = false }) {
  const { user } = useAuth(),
    { saved, sources } = useSaved(),
    [query, update] = useSearchParams();
  const q = query.get("q") || "",
    location = query.get("location") || "",
    role = query.get("role"),
    experience = query.get("experience_level"),
    skill = query.get("skill"),
    page = Math.max(1, Number(query.get("page")) || 1);
  const dates = {
    start_date: query.get("start_date"),
    end_date: query.get("end_date"),
  };
  const available = sources.data?.live_search === "jsearch";
  const initialMode =
    query.get("recently_seen") === "true" ? "recent" : "library";
  const [mode, setMode] = useState(initialMode);
  const [livePath, setLivePath] = useState(null);
  const live = available && mode === "provider";
  useEffect(() => {
    setMode(initialMode);
    setLivePath(null);
  }, [query, initialMode]);
  const results = useData(
    savedOnly
      ? null
      : live
        ? user
          ? livePath
          : null
        : endpoint("jobs/library", {
            q,
            location,
            role,
            experience_level: experience,
            skill,
            page,
            page_size: 12,
            ...dates,
            recently_seen: query.get("recently_seen"),
            exact_location: query.get("exact_location"),
          }),
  );
  function submit(e) {
    e.preventDefault();
    const next = new URLSearchParams(new FormData(e.currentTarget));
    if (live) {
      if (!user) return;
      const path = endpoint("jobs", {
        title: next.get("q").trim(),
        location: next.get("location").trim(),
        country: next.get("country").toLowerCase(),
        page: 1,
        page_size: 10,
      });
      if (path === livePath) results.retry();
      else setLivePath(path);
      return;
    }
    next.delete("source");
    if (mode === "recent") next.set("recently_seen", "true");
    if (
      q === next.get("q") &&
      location === next.get("location") &&
      mode === initialMode &&
      !skill &&
      !role &&
      !experience &&
      !dates.start_date &&
      !dates.end_date &&
      !query.get("exact_location") &&
      page === 1
    ) {
      results.retry();
      return;
    }
    update(next);
  }
  if (savedOnly)
    return (
      <>
        <Header title="Saved jobs" subtitle="Your personal shortlist.">
          <Link className="primary" to="/jobs">
            Explore jobs
          </Link>
        </Header>
        <Panel>
          <State
            query={saved}
            empty="Bookmark jobs in the explorer to see them here."
          >
            {(jobs) => <JobList jobs={jobs} />}
          </State>
        </Panel>
      </>
    );
  return (
    <>
      <Header
        title="Job explorer"
        subtitle="Search job postings in India. Check the original listing for availability before applying."
      />
      <Panel>
        <form key={query.toString()} className="filters" onSubmit={submit}>
          <label className="input-icon">
            <Search />
            <input
              aria-label="Role, company or skill"
              name="q"
              required={live}
              pattern={live ? ".*\\S.*" : undefined}
              placeholder={
                mode === "provider"
                  ? "Role or keywords"
                  : "Role, company or skill"
              }
              defaultValue={q}
              maxLength={200}
            />
          </label>
          <label className="input-icon">
            <MapPin />
            <input
              name="location"
              aria-label="Location"
              placeholder="All locations"
              defaultValue={location}
              maxLength={160}
            />
          </label>
          <select
            name="source"
            value={mode}
            aria-label="Job source"
            onChange={(e) => {
              setMode(e.target.value);
              setLivePath(null);
            }}
          >
            <option value="library">All collected jobs</option>
            <option value="recent">Seen in last 48 hours</option>
            {available && <option value="provider">Live · JSearch</option>}
          </select>
          {live && (
            <input
              name="country"
              aria-label="Country code"
              defaultValue="IN"
              pattern="[A-Za-z]{2}"
              required
              minLength={2}
              maxLength={2}
            />
          )}
          <button
            className="primary"
            disabled={results.loading || (live && !user)}
          >
            Search
          </button>
        </form>
        {live && (
          <p>
            JSearch receives your keywords, location and country via RapidAPI.
            You can run two searches per day, with five shared across the app.
            Limits reset at 05:30 IST. Live results are not saved.
          </p>
        )}
        {query.size > 0 && !live && (
          <div className="inline">
            {skill && <b>Skill · {skill}</b>}
            {role && <span>Role · {role}</span>}
            {experience && <span>Experience · {experience}</span>}
            {(dates.start_date || dates.end_date) && (
              <span>
                {dates.start_date && dates.end_date
                  ? dates.start_date + " – " + dates.end_date
                  : dates.start_date
                    ? "From " + dates.start_date
                    : "Through " + dates.end_date}
              </span>
            )}
            <button
              className="textlink"
              onClick={() => {
                update({});
                setMode("library");
              }}
            >
              Reset filters
            </button>
          </div>
        )}
        {live && !user ? (
          <Link className="textlink" to="/login" state={{ from: "/jobs" }}>
            Sign in to use JSearch
          </Link>
        ) : live && !livePath ? (
          <p>Enter a role or skill to start your search.</p>
        ) : (
          <State query={results}>
            {(data) => (
              <>
                <div className="split summary">
                  <b>
                    {count(live ? data.jobs.length : data.total_results)}{" "}
                    results
                  </b>
                  <span>
                    {data.data_mode === "demo"
                      ? "Demo · fictional listings"
                      : live
                        ? "Live · JSearch"
                        : initialMode === "recent"
                          ? "Seen in last 48 hours"
                          : "Stored listings"}
                  </span>
                </div>
                {data.data_mode === "demo" && <p>{data.notice}</p>}
                <JobList jobs={data.jobs} attribution={data.attribution} />
                {!live && (page > 1 || data.total_results > data.page_size) && (
                  <div className="pagination">
                    <button
                      className="secondary"
                      disabled={page <= 1}
                      onClick={() =>
                        update({ ...Object.fromEntries(query), page: page - 1 })
                      }
                    >
                      <ChevronLeft />
                      Previous
                    </button>
                    Page {page}
                    <button
                      className="secondary"
                      disabled={
                        page * data.page_size >= data.total_results ||
                        page >= 10000
                      }
                      onClick={() =>
                        update({ ...Object.fromEntries(query), page: page + 1 })
                      }
                    >
                      Next
                      <ChevronRight />
                    </button>
                  </div>
                )}
              </>
            )}
          </State>
        )}
      </Panel>
    </>
  );
}
export function JobDetails() {
  const { jobId } = useParams(),
    navigate = useNavigate(),
    job = useData(endpoint("jobs/" + jobId)),
    skills = useData(endpoint("jobs/" + jobId + "/skills"));
  return (
    <>
      <button
        className="textlink back"
        onClick={() =>
          window.history.state?.idx > 0 ? navigate(-1) : navigate("/jobs")
        }
      >
        <ArrowLeft size={16} />
        Back to jobs
      </button>
      <State query={job}>
        {(j) => (
          <Panel className="reading">
            <div className="split">
              <Company job={j} />
              <Save job={j} />
            </div>
            <Header
              title={j.title}
              subtitle={[j.company_name, j.location, formatDate(j.posted_at)]
                .filter(Boolean)
                .join(" · ")}
            />
            <div className="inline">
              <Source name={j.source} country={j.country_code} />
              {j.last_seen_at && (
                <span>Last seen {formatDate(j.last_seen_at)}</span>
              )}
              {j.employment_type}
              <span>
                {j.demo_data
                  ? "Fictional example"
                  : j.description_is_snippet
                    ? "Provider excerpt"
                    : "Full description"}
              </span>
            </div>
            <p className="prose">
              {j.description || "No description was supplied."}
            </p>
            {j.salary_currency &&
              j.salary_period &&
              (j.salary_min != null || j.salary_max != null) && (
                <p>
                  {j.salary_is_predicted ? "Estimated" : "Listed"} pay ·{" "}
                  {[j.salary_min, j.salary_max]
                    .filter((v) => v != null)
                    .map(count)
                    .join(" – ")}{" "}
                  {j.salary_currency} per {j.salary_period}
                </p>
              )}
            <h2>Skill mentions</h2>
            <State query={skills} empty="No skills recorded for this listing.">
              {(items) => (
                <div className="tags">
                  {items.map((i) => (
                    <Link
                      title={i.extraction_method}
                      key={i.canonical_name}
                      to={"/jobs?skill=" + encodeURIComponent(i.canonical_name)}
                    >
                      {i.canonical_name}
                    </Link>
                  ))}
                </div>
              )}
            </State>
            {j.description_is_snippet && (
              <p>
                These mentions may come from the title or an excerpt. Check the
                original listing for requirements.
              </p>
            )}
            {safeUrl(j.source_url) && (
              <a
                className="primary"
                href={j.source_url}
                target="_blank"
                rel="noreferrer"
              >
                Visit original listing <ArrowUpRight />
              </a>
            )}
          </Panel>
        )}
      </State>
    </>
  );
}
