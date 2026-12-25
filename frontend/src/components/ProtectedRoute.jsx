import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Loading } from "./Shared";
export default function ProtectedRoute() {
  const { user, loading } = useAuth(),
    loc = useLocation();
  return loading ? (
    <Loading />
  ) : user ? (
    <Outlet />
  ) : (
    <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />
  );
}
