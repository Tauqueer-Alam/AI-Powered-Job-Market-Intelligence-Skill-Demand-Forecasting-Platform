import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { api, message } from "../api/client";
import { State, Header, Panel, Notice, useData } from "../components/Shared";
import { Password } from "./AuthPages";
const list = (s) => [
  ...new Set(
    s
      .split(",")
      .map((v) => v.trim())
      .filter(Boolean),
  ),
];
export function Profile() {
  const { user } = useAuth(),
    profile = useData("/api/v1/auth/me/profile");
  const [feedback, set] = useState({});
  async function save(e) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    for (const name of ["skills", "career_interests"])
      data[name] = list(data[name]);
    data.full_name = data.full_name.trim() || null;
    set({ busy: true });
    try {
      await api.put("/api/v1/auth/me/profile", data);
      profile.retry();
      set({ done: true });
    } catch (e) {
      set({ error: message(e) });
    }
  }
  return (
    <>
      <Header title="Your profile" subtitle={user.email} />
      <Panel className="reading">
        <State query={profile}>
          {(p) => (
            <form
              className="stack"
              onSubmit={save}
              onChange={() => feedback.done && set({})}
            >
              <div className="pair">
                <label>
                  Full name
                  <input
                    name="full_name"
                    maxLength={120}
                    defaultValue={p.full_name}
                  />
                </label>
                <label>
                  Location
                  <input
                    name="location"
                    maxLength={200}
                    defaultValue={p.location}
                  />
                </label>
                <label>
                  Target role
                  <input
                    name="target_role"
                    maxLength={160}
                    defaultValue={p.target_role}
                  />
                </label>
                <label>
                  Experience level
                  <input
                    name="experience_level"
                    maxLength={40}
                    defaultValue={p.experience_level}
                  />
                </label>
              </div>
              <label>
                Skills, separated by commas
                <input
                  name="skills"
                  defaultValue={p.skills.join(", ")}
                  placeholder="Python, SQL, JavaScript"
                />
              </label>
              <label>
                Career interests, separated by commas
                <input
                  name="career_interests"
                  defaultValue={p.career_interests.join(", ")}
                />
              </label>
              <label>
                Education
                <textarea
                  name="education"
                  maxLength={10000}
                  defaultValue={p.education}
                />
              </label>
              <label>
                Experience
                <textarea
                  name="experience"
                  maxLength={20000}
                  defaultValue={p.experience}
                />
              </label>
              <Notice error={feedback.error} />
              {feedback.done && (
                <p className="success" role="status">
                  Profile saved
                </p>
              )}
              <div className="actions">
                <button className="primary" disabled={feedback.busy}>
                  Save changes
                </button>
                <Link className="secondary" to="/skill-gap">
                  Check skill gap
                </Link>
              </div>
            </form>
          )}
        </State>
      </Panel>
    </>
  );
}
export function Settings() {
  const { clear, user } = useAuth(),
    navigate = useNavigate(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setError("");
    const data = Object.fromEntries(new FormData(e.currentTarget));
    if (data.new_password !== data.confirm) {
      setError("New passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await api.put("/api/v1/auth/me/password", {
        current_password: data.current_password,
        new_password: data.new_password,
      });
      clear();
      navigate("/login", { replace: true, state: { changed: true } });
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Header title="Account settings" subtitle={user.email}>
        <Link className="secondary" to="/profile">
          Edit profile
        </Link>
      </Header>
      <Panel title="Change password" className="reading">
        <form onSubmit={submit} className="stack">
          <p>
            Changing your password ends all refresh sessions. Existing access
            tokens expire at their usual time.
          </p>
          <Password name="current_password" label="Current password" />
          <Password name="new_password" label="New password" fresh />
          <Password name="confirm" label="Confirm new password" fresh />
          <Notice error={error} />
          <button className="primary" disabled={busy}>
            Update password
          </button>
        </form>
      </Panel>
    </>
  );
}
