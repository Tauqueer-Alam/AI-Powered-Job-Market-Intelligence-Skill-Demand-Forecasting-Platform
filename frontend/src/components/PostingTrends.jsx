import { count, Empty, formatDate } from "./Shared";

const names = { greenhouse: "Greenhouse", youth4work: "Youth4work" };
export const sourceName = (source) => names[source] || source || "All sources";
const iso = (day) => day.toISOString().slice(0, 10);

function periodBounds(day, interval) {
  const start = new Date(day.slice(0, 10));
  const end = new Date(start);
  if (interval === "monthly") {
    start.setUTCDate(1);
    end.setUTCMonth(start.getUTCMonth() + 1, 0);
  } else if (interval === "weekly") {
    start.setUTCDate(start.getUTCDate() - ((start.getUTCDay() + 6) % 7));
    end.setTime(start.getTime() + 6 * 86400000);
  }
  const first = iso(start),
    last = iso(end);
  const period =
    interval === "monthly"
      ? first.slice(0, 7)
      : interval === "weekly"
        ? first + "/" + last
        : first;
  return { first, last, period };
}

export function postingWindow(rows, interval, from, through) {
  if (!rows.length) return [];
  const end = through || rows.at(-1).period.split("/").at(-1);
  let cursor = end.length === 7 ? end + "-01" : end.slice(0, 10);
  const limit = { monthly: 6, weekly: 12, daily: 24 }[interval];
  const periods = new Map(rows.map((row) => [row.period, row]));
  const shown = [];
  // Walk the calendar rather than closing gaps between observations.
  while (shown.length < limit && (!from || cursor >= from)) {
    const bounds = periodBounds(cursor, interval);
    shown.unshift({
      ...bounds,
      ...periods.get(bounds.period),
      partial: Boolean(
        (from && bounds.first < from) || (through && bounds.last > through),
      ),
    });
    cursor = iso(new Date(Date.parse(bounds.first) - 86400000));
  }
  return shown;
}

function periodTitle(row, interval) {
  if (interval === "monthly")
    return new Date(row.first).toLocaleDateString("en-GB", {
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    });
  return interval === "daily"
    ? formatDate(row.first)
    : formatDate(row.first, false) + " – " + formatDate(row.last);
}

export function PostingTrends({
  rows,
  interval,
  field,
  label,
  comparison,
  through,
  feeds,
  source,
}) {
  if (!rows.some((row) => row.count != null))
    return <Empty>No dated listings in this window.</Empty>;
  const peak = Math.max(1, ...rows.map((row) => row[field] ?? 0));
  const unit = 10 ** Math.floor(Math.log10(peak));
  const ceiling = Math.max(2, Math.ceil(peak / unit) * unit);
  const partial = rows.some((r) => r.partial);
  const gap = rows.some((r) => r.count == null);
  const ticks = new Set(
    Array.from({ length: 6 }, (_, i) =>
      Math.round((i * (rows.length - 1)) / 5),
    ),
  );
  const sources = feeds.filter((f) => !source || source === f.source);
  const clustered = feeds.find(
    (f) => f.peak_count > 1 && f.peak_count > f.dated_count / 2,
  );
  const width = { daily: "days", weekly: "weeks", monthly: "months" }[interval];
  return (
    <>
      <div
        className="posting-plot"
        role="group"
        aria-label={label + " by posting period"}
      >
        <div className="posting-axis" aria-hidden="true">
          <span>{count(ceiling)}</span>
          <span>{ceiling % 2 ? "" : count(ceiling / 2)}</span>
          <span>0</span>
        </div>
        {rows.map((row, i) => {
          const title = periodTitle(row, interval);
          const value = row[field];
          const text =
            value == null
              ? "No recorded listings"
              : label + " · " + count(value);
          const parts =
            !source && field === "count" && value != null
              ? sources
                  .map((f) => {
                    const item = f.breakdown.find(
                      (p) => p.period === row.period,
                    );
                    return (
                      item && sourceName(f.source) + " · " + count(item.count)
                    );
                  })
                  .filter(Boolean)
              : [];
          const notes = [
            text,
            comparison &&
              row.count != null &&
              count(row.companies) + " companies",
            ...parts,
            row.partial && "Partial period",
          ].filter(Boolean);
          return (
            <div
              key={row.period}
              className={"posting-period" + (row.partial ? " partial" : "")}
              role="group"
              tabIndex={0}
              aria-label={[title, ...notes].join(", ")}
              onKeyDown={(e) => {
                if (e.key === "ArrowRight")
                  e.currentTarget.nextElementSibling?.focus();
                if (e.key === "ArrowLeft")
                  e.currentTarget.previousElementSibling?.focus();
                if (e.key === "Escape") e.currentTarget.blur();
              }}
            >
              {value == null ? (
                <span className="no-point">—</span>
              ) : (
                <>
                  <i style={{ height: (100 * value) / ceiling + "%" }} />
                  {comparison && (
                    <i
                      className="compare-bar"
                      style={{ height: (100 * row.companies) / ceiling + "%" }}
                    />
                  )}
                  {rows.length <= 6 && (
                    <b style={{ bottom: (100 * value) / ceiling + "%" }}>
                      {count(value)}
                    </b>
                  )}
                </>
              )}
              {ticks.has(i) && (
                <span className="tick">
                  {interval === "monthly"
                    ? title.split(" ")[0]
                    : formatDate(row.first, false)}
                </span>
              )}
              <div
                className="tooltip"
                aria-hidden="true"
                style={i >= rows.length / 2 ? { right: 0 } : { left: 0 }}
              >
                {title}
                {notes.map((note) => (
                  <b key={note}>{note}</b>
                ))}
              </div>
            </div>
          );
        })}
      </div>
      <small className="footnote">
        {rows.length} calendar {width}
        {through && " · Through " + formatDate(through)}
        {partial && " · Stripes show partial periods"}
        {gap && " · Dashes mark missing observations"}
      </small>
      {clustered &&
        (!source || source === clustered.source) &&
        clustered.peak_date >= rows[0].first &&
        clustered.peak_date <= rows.at(-1).last && (
          <small className="posting-warning">
            {count(clustered.peak_count)} {sourceName(clustered.source)}{" "}
            listings share {formatDate(clustered.peak_date)}.
          </small>
        )}
      <details className="posting-info">
        <summary>
          {source === "greenhouse" ? "Why Greenhouse?" : "About these dates"}
        </summary>
        <p>
          {source === "greenhouse" &&
            "Greenhouse reports each employer’s first publication date. "}
          These are posting dates from a snapshot of job listings. They cannot
          measure hiring growth.
          {clustered &&
            source &&
            clustered.source !== source &&
            " " +
              count(clustered.peak_count) +
              " of " +
              count(clustered.dated_count) +
              " " +
              sourceName(clustered.source) +
              " listings share " +
              formatDate(clustered.peak_date) +
              ". Choose All sources to include them."}
        </p>
        {sources.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>Period</th>
                {sources.map((f) => (
                  <th key={f.source}>{sourceName(f.source)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.period}>
                  <td>{periodTitle(row, interval)}</td>
                  {sources.map((f) => (
                    <td key={f.source}>
                      {count(
                        f.breakdown.find((r) => r.period === row.period)?.count,
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
            <caption>Job listings by source</caption>
          </table>
        )}
      </details>
    </>
  );
}
