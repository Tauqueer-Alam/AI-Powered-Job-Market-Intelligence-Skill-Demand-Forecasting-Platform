import { createContext, useContext, useEffect, useState } from "react";
import { api, setAccessToken, refreshSession } from "../api/client";
const Auth = createContext(null);
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null),
    [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    function expired() {
      setUser(null);
    }
    window.addEventListener("session-expired", expired);
    refreshSession()
      .then((data) => {
        if (active) setUser(data.user);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      window.removeEventListener("session-expired", expired);
    };
  }, []);
  async function enter(path, values) {
    const { data } = await api.post("/api/v1/auth/" + path, values);
    setAccessToken(data.access_token);
    setUser(data.user);
  }
  function clear() {
    setAccessToken(null);
    setUser(null);
  }
  async function logout() {
    await api.post("/api/v1/auth/logout");
    clear();
  }
  return (
    <Auth.Provider value={{ user, loading, enter, logout, clear }}>
      {children}
    </Auth.Provider>
  );
}
export const useAuth = () => useContext(Auth);
