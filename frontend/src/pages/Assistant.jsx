import { useState, useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  Sparkles,
  ArrowUp,
  Plus,
  MessageCircle,
  BookOpen,
  ArrowUpRight,
} from "lucide-react";
import { api, message } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  State,
  useData,
  endpoint,
  Header,
  Panel,
  Notice,
} from "../components/Shared";
const prompts = [
  "Which skills are in demand?",
  "How can I build a data analyst portfolio?",
  "Which locations have the most listings?",
  "How do I prepare for technical interviews?",
];
const homePrompts = [
  "Which skills should I learn to become an AI engineer?",
  "What skills should I work on?",
  "How do I prepare for technical interviews?",
];
export default function Assistant({ compact = false }) {
  const { user, loading } = useAuth();
  return loading ? null : (
    <Conversation key={user?.id || "guest"} user={user} compact={compact} />
  );
}
function Conversation({ user, compact }) {
  const location = useLocation();
  const status = useData(compact ? null : endpoint("assistant/status"));
  const sessions = useData(
    user && !compact ? endpoint("assistant/sessions") : null,
  );
  const [id, choose] = useState(
      user && !compact ? location.state?.threadId || "" : "",
    ),
    [draft, write] = useState(""),
    [pending, set] = useState(""),
    [error, fail] = useState(""),
    [guest, add] = useState([]);
  const history = useData(
    id ? endpoint("assistant/sessions/" + id + "/messages") : null,
  );
  const rows = user ? history.data || [] : guest;
  const last = rows.at(-1);
  const suggestions = (compact ? homePrompts : prompts).map((q) => (
    <button key={q} onClick={() => send(q)}>
      {q}
    </button>
  ));
  const messages = useRef(null);
  useEffect(() => {
    const box = messages.current;
    if (box && (rows.length || pending)) {
      const latest = box.querySelector("article:last-of-type");
      box.scrollTop = pending ? box.scrollHeight : latest?.offsetTop || 0;
    }
  }, [rows.length, pending]);
  function select(next) {
    if (pending) return;
    choose(next);
    fail("");
    write("");
    add([]);
  }
  async function send(value) {
    const content = value.trim();
    if (!content || pending) return;
    set(content);
    fail("");
    write("");
    try {
      if (!user) {
        const { data } = await api.post(
          endpoint("assistant/public/messages"),
          { content },
          { timeout: 90000 },
        );
        add((prev) => [
          ...prev,
          { role: "user", content },
          { ...data, content: data.answer, role: "assistant" },
        ]);
      } else {
        let current = id;
        if (!current) {
          const { data } = await api.post(endpoint("assistant/sessions"), {
            title: content.slice(0, 80),
          });
          current = data.id;
          choose(current);
        }
        await api.post(
          endpoint("assistant/sessions/" + current + "/messages"),
          { content },
          { timeout: 90000 },
        );
        history.retry();
        if (!compact) sessions.retry();
      }
    } catch (e) {
      write(content);
      fail(message(e));
    } finally {
      set("");
    }
  }
  return (
    <>
      {!compact && (
        <Header
          title="AI career assistant"
          subtitle={
            user ? (
              "Answers grounded in career guides and stored market data."
            ) : (
              <>
                You're chatting as a guest.{" "}
                <Link
                  className="textlink"
                  to="/login"
                  state={{ from: "/assistant" }}
                >
                  {status.data?.generation_configured
                    ? "Sign in for Gemini and saved chats"
                    : "Sign in to save chats"}
                </Link>
              </>
            )
          }
        >
          <button
            className="secondary"
            disabled={!!pending}
            onClick={() => select("")}
          >
            <Plus />
            New chat
          </button>
        </Header>
      )}
      <div className={compact ? "home-assistant" : user ? "chat-layout" : ""}>
        {user && !compact && (
          <Panel title="Conversations" className="threads">
            <State query={sessions} empty="No conversations yet.">
              {(data) =>
                data.map((s) => (
                  <button
                    key={s.id}
                    aria-pressed={id === s.id}
                    onClick={() => select(s.id)}
                    disabled={!!pending}
                  >
                    <MessageCircle size={16} />
                    <span>{s.title}</span>
                  </button>
                ))
              }
            </State>
          </Panel>
        )}
        <section className="panel chat">
          {compact ? (
            <div className="panel-head">
              <h2>
                <Sparkles size={18} />
                AI career assistant
              </h2>
              <div className="inline">
                {(id || rows.length > 0) && (
                  <button
                    className="icon"
                    title="New chat"
                    aria-label="New chat"
                    disabled={!!pending}
                    onClick={() => select("")}
                  >
                    <Plus />
                  </button>
                )}
                {(user || !rows.length) && (
                  <Link
                    className="icon"
                    to="/assistant"
                    state={id ? { threadId: id } : null}
                    title="Open full assistant"
                    aria-label="Open full assistant"
                  >
                    <ArrowUpRight />
                  </Link>
                )}
              </div>
            </div>
          ) : (
            <div className="rag-status">
              <span className={status.data?.guide_match ? "ready" : ""} />
              {status.loading
                ? "Preparing career guides…"
                : status.data?.retrieval === "semantic"
                  ? "Semantic search"
                  : status.data?.retrieval === "keyword"
                    ? "Keyword search"
                    : "Career guides unavailable"}{" "}
              ·{" "}
              {user && status.data?.generation_configured
                ? "Gemini with local fallback"
                : "Local answers"}
            </div>
          )}
          <div ref={messages} className="messages" aria-live="polite">
            <Notice {...history} />
            {!rows.length &&
              !pending &&
              !history.loading &&
              !history.error &&
              (compact ? (
                <div className="quick-start">
                  <p>
                    What would you like to work on?
                    <small>
                      Ask about a role, compare skills or plan your next
                      project.
                    </small>
                  </p>
                  {suggestions}
                </div>
              ) : (
                <div className="intro">
                  <i>
                    <Sparkles />
                  </i>
                  <h2>What would you like to explore?</h2>
                  <p>Ask about a role, a skill or your next career step.</p>
                  <div className="pair">{suggestions}</div>
                </div>
              ))}
            {rows.map((r, i) => (
              <article className={"bubble " + r.role} key={r.id || i}>
                {r.role === "assistant" && (
                  <b>
                    <Sparkles size={15} />
                    {r.model_name ||
                      (r.citations?.length
                        ? "Local evidence"
                        : "Career assistant")}
                  </b>
                )}
                <div>{r.content}</div>
                {r.citations?.length > 0 && (
                  <div className="citations">
                    {r.citations.map((c, j) =>
                      c.source_type === "job_listing" ? (
                        <Link
                          key={j}
                          className="textlink"
                          to={"/jobs/" + encodeURIComponent(c.source_id)}
                        >
                          <BookOpen size={12} />
                          {c.title}
                        </Link>
                      ) : (
                        <span key={j} title={c.source_type}>
                          <BookOpen size={12} />
                          {c.title.replace(/\.md$/, "").replaceAll("_", " ")}
                          {c.chunk_index != null
                            ? " · " + (c.chunk_index + 1)
                            : ""}
                        </span>
                      ),
                    )}
                  </div>
                )}
              </article>
            ))}
            {!pending &&
              !draft &&
              last?.role === "assistant" &&
              !last.model_name &&
              !last.citations?.length && (
                <div
                  className="chat-suggestions"
                  aria-label="Suggested questions"
                  role="group"
                >
                  {suggestions}
                </div>
              )}
            {pending && (
              <>
                <article className="bubble user">{pending}</article>
                <p role="status">Replying…</p>
              </>
            )}
          </div>
          <Notice error={error} />
          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              send(draft);
            }}
          >
            <textarea
              rows={compact ? 1 : 2}
              aria-label="Message"
              value={draft}
              placeholder={
                compact ? "Ask a question…" : "Ask a career question…"
              }
              maxLength={4000}
              onChange={(e) => write(e.target.value)}
              disabled={!!pending}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  send(draft);
                }
              }}
            />
            <button
              className="primary"
              aria-label="Send"
              disabled={!draft.trim() || !!pending}
            >
              <ArrowUp />
            </button>
          </form>
          <small className="footnote">
            {compact && !user ? (
              <>
                Local answers ·{" "}
                <Link
                  className="textlink"
                  to="/login"
                  state={{ from: "/assistant" }}
                >
                  Sign in for Gemini
                </Link>
              </>
            ) : user ? (
              "Gemini may process your question and relevant evidence. Avoid sharing sensitive details."
            ) : (
              "Guest answers use local sources. Guest messages are not saved."
            )}
          </small>
        </section>
      </div>
    </>
  );
}
