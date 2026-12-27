import { useEffect, useState, useCallback, Component } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowUpRight, Inbox, RefreshCw } from "lucide-react";
import { api, message } from "../api/client";
export function useData(path) {
  const [state, set] = useState({}),
    [version, setVersion] = useState(0);
  const retry = useCallback(() => setVersion((x) => x + 1), []);
  useEffect(() => {
    if (!path) {
      set({});
      return;
    }
    const ctl = new AbortController();
    set({ path, loading: true });
    Promise.resolve()
      .then(() =>
        ctl.signal.aborted
          ? {}
          : api.get(path, {
              signal: ctl.signal,
              timeout: path.endsWith("assistant/status")
                ? 90000
                : api.defaults?.timeout,
            }),
      )
      .then(({ data }) => {
        if (!ctl.signal.aborted) set({ path, data });
      })
      .catch((e) => {
        if (!ctl.signal.aborted) set({ path, error: message(e) });
      });
    return () => ctl.abort();
  }, [path, version]);
  return { retry, ...(state.path === path ? state : { loading: !!path }) };
}
export function withParams(path, params = {}) {
  const q = new URLSearchParams(
    Object.entries(params).filter(([, v]) => v != null && v !== ""),
  ).toString();
  return path + (q ? "?" + q : "");
}
export function endpoint(path, params) {
  return withParams("/api/v1/" + path, params);
}
export function formatDate(value, year = true) {
  if (!value) return "Undated";
  const date = new Date(
    value.slice(0, 10).length === 7 ? value.slice(0, 7) + "-01" : value,
  );
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: year ? "numeric" : undefined,
    timeZone: "UTC",
  });
}
export const count = (n) =>
  n == null
    ? "—"
    : Number(n).toLocaleString("en-GB", { maximumFractionDigits: 2 });
export function Header({ title, subtitle, children }) {
  return (
    <div className="heading">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {children && <div className="actions">{children}</div>}
    </div>
  );
}
export function Notice({ error, retry }) {
  return error ? (
    <div role="alert" className="notice">
      <AlertCircle size={17} />
      <span>{error}</span>
      {retry && (
        <button onClick={retry}>
          <RefreshCw size={15} />
          Retry
        </button>
      )}
    </div>
  ) : null;
}
export function Loading() {
  return (
    <div className="skeleton" role="status" aria-label="Loading">
      <i />
      <i />
      <i />
    </div>
  );
}
export function State({
  query,
  children,
  empty = "No matches. Try a different search.",
}) {
  if (query.loading) return <Loading />;
  if (query.error) return <Notice {...query} />;
  if (!query.data || (Array.isArray(query.data) && !query.data.length))
    return <Empty>{empty}</Empty>;
  return children(query.data);
}
export function Empty({ children }) {
  return (
    <div className="empty">
      <Inbox />
      {children}
    </div>
  );
}
export function Brand() {
  return (
    <Link className="brand" to="/" aria-label="TalentTrend AI home">
      <svg
        width="34"
        height="34"
        viewBox="0 0 36 36"
        fill="none"
        aria-hidden="true"
      >
        <rect width="36" height="36" rx="10" fill="#0dab77" />
        <path
          d="M8 26V18L13 15V26ZM16 26V13L21 10V26ZM24 26V8L29 5V26Z"
          fill="white"
        />
      </svg>
      TalentTrend<span>AI</span>
    </Link>
  );
}
export function Panel({ title, action, children, className = "" }) {
  return (
    <section className={"panel " + className}>
      {title && (
        <div className="panel-head">
          <h2>{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
const names = {
  greenhouse: "Greenhouse",
  ashby: "Ashby",
  lever: "Lever",
  youth4work: "Youth4work",
  adzuna: "Adzuna",
  jsearch: "JSearch",
};
export const sourceName = (source) => names[source] || source || "All sources";
export function Source({ name, country, attribution }) {
  const urls = {
    adzuna:
      "https://www.adzuna." +
      ({ gb: "co.uk", in: "in", ca: "ca", au: "com.au", de: "de", fr: "fr" }[
        country?.toLowerCase()
      ] || "com") +
      "/",
    jsearch: "https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch",
  };
  const url = attribution?.href || urls[name];
  return url && safeUrl(url) ? (
    <a target="_blank" rel="noreferrer" className="source" href={url}>
      {attribution?.label || sourceName(name)} <ArrowUpRight size={13} />
    </a>
  ) : (
    <span>{sourceName(name)}</span>
  );
}
export function safeUrl(url) {
  try {
    return ["http:", "https:"].includes(new URL(url).protocol) ? url : null;
  } catch {
    return null;
  }
}
export class Boundary extends Component {
  state = { broken: false };
  static getDerivedStateFromError() {
    return { broken: true };
  }
  render() {
    return this.state.broken ? (
      <div className="empty">
        <AlertCircle />
        This view could not load.{" "}
        <a className="primary" href="/">
          Return to overview
        </a>
      </div>
    ) : (
      this.props.children
    );
  }
}
