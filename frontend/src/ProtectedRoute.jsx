import { Navigate } from "react-router-dom";
import { useAuth } from "./AuthContext";

// Logged-out visitors are sent to the landing page with the login pop-up open
export default function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <p className="page-loading">Loading…</p>;
  if (!user) return <Navigate to="/?auth=login" replace />;
  return children;
}
