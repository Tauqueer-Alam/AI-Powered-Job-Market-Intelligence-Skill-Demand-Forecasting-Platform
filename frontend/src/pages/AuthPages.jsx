import { useId, useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { Eye, EyeOff, ArrowRight } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { message } from "../api/client";
import { Brand, Notice } from "../components/Shared";
import { Landscape } from "../components/AppShell";
export function Password({
  name = "password",
  label = "Password",
  fresh = false,
}) {
  const id = useId();
  const [shown, setShown] = useState(false);
  const field = name === "confirm" ? "password confirmation" : label.toLowerCase();
  return (
    <div className="password-field">
      <label htmlFor={id}>{label}</label>
      <div className="password">
        <input
          id={id}
          type={shown ? "text" : "password"}
          name={name}
          autoComplete={fresh ? "new-password" : "current-password"}
          required
          minLength={fresh ? 12 : 1}
          maxLength={128}
          placeholder={fresh ? "At least 12 characters" : "Enter your password"}
        />
        <button
          type="button"
          className="icon"
          aria-controls={id}
          aria-label={`${shown ? "Hide" : "Show"} ${field}`}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => setShown((visible) => !visible)}
        >
          {shown ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
        </button>
      </div>
    </div>
  );
}
export default function AuthPage({ register = false }) {
  const { enter, user, loading } = useAuth(),
    { state } = useLocation(),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  if (user)
    return (
      <Navigate
        replace
        to={/^\/(?!\/)/.test(state?.from) ? state.from : "/dashboard"}
      />
    );
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await enter(
        register ? "register" : "login",
        Object.fromEntries(new FormData(e.currentTarget)),
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth">
      <section>
        <Brand />
        <div>
          <h1>Find your way through the job market.</h1>
          <p>
            Explore hiring patterns, discover skills in demand and build your
            own career plan.
          </p>
        </div>
        <Landscape />
      </section>
      <div>
        <form onSubmit={submit} className="stack">
          <Brand />
          <h1>{register ? "Create your account" : "Welcome back"}</h1>
          <p>
            {register
              ? "Save jobs and tailor insights to your skills."
              : "Sign in to your TalentTrend workspace."}
          </p>
          {state?.changed && (
            <p className="success">Password updated. Sign in again.</p>
          )}
          <Notice error={error} />
          {register && (
            <label>
              Full name
              <input
                required
                name="full_name"
                autoComplete="name"
                maxLength={120}
              />
            </label>
          )}
          <label>
            Email address
            <input
              required
              type="email"
              autoComplete="email"
              name="email"
              placeholder="you@example.com"
            />
          </label>
          <Password fresh={register} />
          <button disabled={busy || loading} className="primary">
            {busy ? "Please wait…" : register ? "Create account" : "Sign in"}{" "}
            <ArrowRight size={17} />
          </button>
          <p>
            {register ? "Already have an account? " : "New to TalentTrend? "}
            <Link
              className="textlink"
              state={state}
              to={register ? "/login" : "/register"}
            >
              {register ? "Sign in" : "Create account"}
            </Link>
          </p>
          <Link to="/">← Back to market overview</Link>
        </form>
      </div>
    </main>
  );
}
