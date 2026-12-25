import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { Boundary } from "./components/Shared";
import AppShell from "./components/AppShell";
import ProtectedRoute from "./components/ProtectedRoute";
import DashboardPage from "./pages/DashboardPage";
import AuthPage from "./pages/AuthPages";
import { Jobs, JobDetails } from "./pages/Jobs";
import { Analytics, Forecast, SkillGap } from "./pages/Analytics";
import { Profile, Settings } from "./pages/Account";
import Assistant from "./pages/Assistant";
export default function App() {
  const { pathname } = useLocation();
  return (
    <AuthProvider>
      <Boundary key={pathname}>
        <Routes>
          <Route path="/login" element={<AuthPage />} />
          <Route path="/register" element={<AuthPage register />} />
          <Route element={<AppShell />}>
            <Route index element={<DashboardPage />} />
            <Route path="jobs" element={<Jobs />} />
            <Route path="jobs/:jobId" element={<JobDetails />} />
            {["skills", "salary", "locations"].map((kind) => (
              <Route
                key={kind}
                path={"analytics/" + kind}
                element={<Analytics kind={kind} />}
              />
            ))}
            <Route path="forecast" element={<Forecast />} />
            <Route path="assistant" element={<Assistant />} />
            <Route element={<ProtectedRoute />}>
              <Route path="dashboard" element={<DashboardPage />} />
              <Route path="saved" element={<Jobs savedOnly />} />
              <Route path="skill-gap" element={<SkillGap />} />
              <Route path="profile" element={<Profile />} />
              <Route path="settings" element={<Settings />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Boundary>
    </AuthProvider>
  );
}
