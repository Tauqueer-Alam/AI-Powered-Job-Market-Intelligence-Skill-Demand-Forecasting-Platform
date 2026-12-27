import { useState, useEffect, useRef, createContext, useContext } from "react";
import {
  NavLink,
  Link,
  Outlet,
  useNavigate,
  useLocation,
} from "react-router-dom";
import {
  LayoutDashboard,
  BriefcaseBusiness,
  Bookmark,
  ChartNoAxesColumn,
  Wallet,
  MapPin,
  ChartSpline,
  ScanSearch,
  Sparkles,
  Settings,
  UserRound,
  PanelLeft,
  Search,
  ChevronRight,
  ChevronDown,
  CircleHelp,
  LogOut,
  X,
  ArrowUpRight,
  Menu,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  Brand,
  Notice,
  useData,
  formatDate,
  sourceName,
  count,
} from "./Shared";
import { api, message } from "../api/client";
const groups = [
  [
    "Workspace",
    [
      ["/", "Overview", LayoutDashboard],
      ["/jobs", "Job explorer", BriefcaseBusiness],
      ["/saved", "Saved jobs", Bookmark],
    ],
  ],
  [
    "Market insights",
    [
      ["/analytics/skills", "Skill demand", ChartNoAxesColumn],
      ["/analytics/salary", "Salary insights", Wallet],
      ["/analytics/locations", "Locations", MapPin],
      ["/forecast", "Forecasts", ChartSpline],
    ],
  ],
  [
    "Career tools",
    [
      ["/skill-gap", "Skill gap", ScanSearch],
      ["/assistant", "AI assistant", Sparkles],
    ],
  ],
];
const Saved = createContext(null);
export const useSaved = () => useContext(Saved);
export function Landscape() {
  return (
    <svg
      viewBox="0 0 240 106"
      aria-hidden="true"
      className="landscape"
      preserveAspectRatio="none"
    >
      <circle cx="168" cy="44" r="29" fill="#ffda88" />
      <path
        d="M0 65L44 39L68 49L127 15L177 52L204 32L240 55V106H0"
        fill="#a5dfc7"
      />
      <path d="M76 58L127 15L157 38L133 29L129 38L118 33Z" fill="#effff5" />
      <path d="M0 49Q58 46 138 75Q190 50 240 43V106H0" fill="#4eb88e" />
      <path d="M0 62Q89 100 182 74L240 65V106H0" fill="#258462" />
      <path d="M0 97Q98 67 240 101V106H0" fill="#14654e" />
      <path
        d="M80 106 Q172 91 128 85 T149 72 Q112 78 134 83 T132 106"
        fill="#defaea"
      />
      {[0, 13, 28, 43, 56, 183, 199, 216, 234].map((x, i) => (
        <path
          key={x}
          d="M0 0l-7 16h4l-8 15h6l-9 15h28L5 31h6L3 16h4Z"
          fill="#125a45"
          transform={
            "translate(" +
            x +
            " " +
            ((i % 3) * 8 + 46) +
            ") scale(" +
            (1.25 - (i % 3) * 0.24) +
            ")"
          }
        />
      ))}
    </svg>
  );
}
export default function AppShell() {
  const { user, logout, loading } = useAuth(),
    navigate = useNavigate(),
    loc = useLocation();
  const [collapsed, collapse] = useState(false),
    [mobile, open] = useState(false),
    [menu, show] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState("");
  const help = useRef(null),
    search = useRef(null),
    userMenu = useRef(null);
  const saved = useData(user ? "/api/v1/jobs/saved" : null),
    sources = useData("/api/v1/analytics/data-sources");
  const [starting, setStarting] = useState(false);
  useEffect(() => {
    if (!sources.loading) return setStarting(false);
    const timer = setTimeout(() => setStarting(true), 5000);
    return () => clearTimeout(timer);
  }, [sources.loading]);
  const [group, items] = groups.find(([, links]) =>
    links.some(([path]) => path === loc.pathname),
  ) || ["Workspace", []];
  useEffect(() => {
    window.scrollTo?.({ top: 0, left: 0 });
  }, [loc.pathname, loc.search]);
  const current =
    items.find(([path]) => path === loc.pathname)?.[1] ||
    {
      "/dashboard": "Overview",
      "/settings": "Settings",
      "/profile": "Profile",
    }[loc.pathname] ||
    "Job details";
  useEffect(() => {
    document.title = current + " · TalentTrend AI";
    function key(e) {
      if (e.key === "Escape") {
        open(false);
        show(false);
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        search.current?.focus();
      }
    }
    function outside(e) {
      if (!userMenu.current?.contains(e.target)) show(false);
    }
    document.addEventListener("keydown", key);
    document.addEventListener("pointerdown", outside);
    return () => {
      document.removeEventListener("keydown", key);
      document.removeEventListener("pointerdown", outside);
    };
  }, [current]);
  async function toggle(job) {
    if (!user) {
      navigate("/login", { state: { from: loc.pathname + loc.search } });
      return;
    }
    setBusy(job.id);
    setError("");
    try {
      await api.request({
        method: saved.data?.some((item) => item.id === job.id)
          ? "delete"
          : "put",
        url: "/api/v1/jobs/saved/" + job.id,
      });
      saved.retry();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy("");
    }
  }
  return (
    <Saved.Provider value={{ saved, toggle, busy, sources }}>
      <div
        className={
          "shell" +
          (collapsed ? " collapsed" : "") +
          (mobile ? " mobile-open" : "")
        }
      >
        {mobile && (
          <button
            aria-label="Close navigation"
            className="scrim"
            onClick={() => open(false)}
          />
        )}
        <aside className="sidebar">
          <div className="logo">
            <Brand />
            <button
              className="icon mobile"
              aria-label="Close menu"
              onClick={() => open(false)}
            >
              <X />
            </button>
          </div>
          <nav aria-label="Main">
            {groups.map(([name, links]) => (
              <section key={name}>
                <h3>{name}</h3>
                {links.map(([path, label, Icon]) => (
                  <NavLink
                    end={path === "/"}
                    className={({ isActive }) =>
                      "navitem " +
                      (isActive ||
                      (path === "/" && loc.pathname === "/dashboard")
                        ? "selected"
                        : "")
                    }
                    key={path}
                    to={path === "/" && user ? "/dashboard" : path}
                    onClick={() => open(false)}
                  >
                    <Icon />
                    {label}
                    {path === "/saved" && user && (
                      <small>{saved.data?.length || 0}</small>
                    )}
                    {path === "/assistant" && (
                      <span className="ai-mark" aria-hidden="true">
                        AI
                      </span>
                    )}
                  </NavLink>
                ))}
              </section>
            ))}
          </nav>
          <Link className="promo" to="/assistant">
            <Sparkles size={20} />
            <b>Plan your next move</b>
            <span>
              Ask the AI assistant <ArrowUpRight size={14} />
            </span>
            <Landscape />
          </Link>
          <div className="sidebar-foot">
            <NavLink className="navitem" to="/settings">
              <Settings />
              Settings
            </NavLink>
            <button
              className="navitem"
              onClick={() => help.current.showModal()}
            >
              <CircleHelp />
              Help &amp; data
            </button>
          </div>
        </aside>
        <div className="workspace">
          <header className="topbar">
            <button
              className="icon desktop"
              aria-label="Toggle sidebar"
              onClick={() => collapse(!collapsed)}
            >
              <PanelLeft />
            </button>
            <button
              className="icon mobile"
              aria-label="Open menu"
              onClick={() => open(true)}
            >
              <Menu />
            </button>
            <div className="crumb">
              {group}
              <ChevronRight size={14} />
              <strong>{current}</strong>
            </div>
            <form
              className="search"
              role="search"
              onSubmit={(e) => {
                e.preventDefault();
                navigate(
                  "/jobs?q=" + encodeURIComponent(search.current.value.trim()),
                );
              }}
            >
              <Search size={17} />
              <input
                ref={search}
                placeholder="Search jobs or skills…"
                maxLength={200}
                aria-label="Search jobs, companies or skills"
              />
              <kbd>Ctrl K</kbd>
            </form>
            {!loading &&
              (user ? (
                <div className="user" ref={userMenu}>
                  <button
                    aria-label="Account menu"
                    onClick={() => show(!menu)}
                    aria-expanded={menu}
                  >
                    <span className="avatar">
                      {user.email.slice(0, 2).toUpperCase()}
                    </span>
                    <ChevronDown size={14} />
                  </button>
                  {menu && (
                    <div className="popup">
                      <b>{user.email}</b>
                      <Link to="/profile">
                        <UserRound />
                        Profile
                      </Link>
                      <Link to="/settings">
                        <Settings />
                        Settings
                      </Link>
                      <button
                        onClick={async () => {
                          try {
                            await logout();
                            navigate("/");
                          } catch (e) {
                            setError(message(e));
                          }
                        }}
                      >
                        <LogOut />
                        Sign out
                      </button>
                    </div>
                  )}
                </div>
              ) : (
                <>
                  <Link className="signin" to="/login">
                    Sign in
                  </Link>
                  <Link className="primary" to="/register">
                    Get started <ArrowUpRight size={16} />
                  </Link>
                </>
              ))}
          </header>
          <main className="content">
            {starting && (
              <p role="status">
                Connecting to the job database. The first visit after a quiet
                period can take about a minute.
              </p>
            )}
            <Notice error={error || saved.error} />
            <Outlet />
          </main>
        </div>
        <dialog ref={help}>
          <div className="panel-head">
            <h2>About your workspace</h2>
            <button
              className="icon"
              aria-label="Close"
              onClick={() => help.current.close()}
            >
              <X />
            </button>
          </div>
          <p>
            Search stored vacancies with Ctrl K. Select a skill or location to
            see matching jobs. Sign in to save jobs, compare your skills and
            keep conversations.
          </p>
          <h3>Data coverage</h3>
          <p>
            {sources.data
              ? count(sources.data.unique_jobs) +
                " source records · " +
                count(sources.data.usable_descriptions) +
                " full descriptions · " +
                count(sources.data.jobs_with_extracted_skills) +
                " listings with skill evidence. Last collected " +
                formatDate(sources.data.last_successful_sync) +
                "."
              : "Collection data unavailable."}
          </p>
          {sources.data?.providers?.length > 0 && (
            <ul>
              {sources.data.providers.map((p) => (
                <li key={p.provider}>
                  <b>{sourceName(p.provider)}</b> · {count(p.unique_jobs)}{" "}
                  listings · last seen {formatDate(p.last_successful_sync)}
                </li>
              ))}
            </ul>
          )}
          <p>
            We check Greenhouse, Ashby and Lever employer boards and sample
            recent Youth4work listings daily. Older postings may have closed.
            Confirm availability on the original site.
          </p>
          <p>
            We check for duplicate links and matching employer, title, city
            and date across sources. Some duplicates may remain. Only Greenhouse
            and Ashby publication dates enter trend charts.
          </p>
          <h3>How your data is used</h3>
          <p>
            Guest chat uses local sources and messages are not saved. Signed-in
            chats are saved and may send your question and relevant context to
            Google Gemini. Leave out personal details.
          </p>
          {sources.data?.live_search === "jsearch" && (
            <p>
              Live search sends keywords, location and country to JSearch via
              RapidAPI. Results stay out of the job database and charts.
            </p>
          )}
          <button className="primary" onClick={() => help.current.close()}>
            Got it
          </button>
        </dialog>
      </div>
    </Saved.Provider>
  );
}
