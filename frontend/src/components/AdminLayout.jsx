import { useEffect, useState } from "react";
import { Navigate, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import { api } from "../api";
import Logo from "./Logo";
import Popover from "./Popover";
import SignOutConfirm from "./SignOutConfirm";
import Avatar from "./Avatar";

// The frame around every admin page: a sidebar on the left, the page on the right.
// Only admins get in; everyone else is sent to the admin sign-in page.
export default function AdminLayout() {
  const { user, loading, reloadUser } = useAuth();
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);

  // Re-check every 30 seconds: if another admin removed this person's access, they leave the admin area.
  // A failed check (e.g. a network blip) is ignored, so nobody is signed out by accident.
  useEffect(() => {
    const timer = setInterval(() => {
      api("/api/me").then((me) => { if (me.role !== "admin") reloadUser(); }).catch(() => {});
    }, 30000);
    return () => clearInterval(timer);
  }, [reloadUser]);

  if (loading) return <p className="page-loading">Loading…</p>;
  if (!user) return <Navigate to="/admin/login" replace />;
  if (user.role !== "admin") return <Navigate to="/dashboard" replace />;   // signed in, but not (or no longer) an admin

  // Signing out of the ADMIN area only: you stay signed in and go back to your own dashboard.
  // (To end your session completely, use Log Out from your profile.)
  function leaveAdmin() {
    setConfirming(false);
    navigate("/dashboard");
  }

  return (
    <div className="admin-shell">
      <aside className="admin-side">
        <NavLink to="/admin" end className="brand"><Logo color="#fff" /> <span>Paysplit <small>Admin</small></span></NavLink>
        <nav aria-label="Admin">
          <NavLink to="/admin" end>Overview</NavLink>
          <NavLink to="/admin/users">Manage Users</NavLink>
          <NavLink to="/admin/salary-payments">Salary Payments</NavLink>
          <NavLink to="/admin/reviews">Reviews &amp; Tools</NavLink>
          <NavLink to="/admin/admins">Admins</NavLink>
          <NavLink to="/admin/settings">Settings</NavLink>
        </nav>
        <div className="admin-me">
          <Avatar person={user} />
          <span><strong>{user.firstName}</strong><small>{user.email}</small></span>
        </div>
        <button type="button" className="btn-glass" onClick={() => setConfirming(true)}>Sign out of admin</button>
      </aside>
      <main className="admin-main">
        <Outlet />
      </main>
      {confirming && (
        <Popover label="Sign out of admin" onClose={() => setConfirming(false)}>
          <SignOutConfirm onCancel={() => setConfirming(false)} onConfirm={leaveAdmin}
            title="Sign out of the admin dashboard?"
            text="You'll go back to your personal PaySplit dashboard and stay signed in there. You can return to the admin area from the Admin tab."
            confirmLabel="Sign out of admin" />
        </Popover>
      )}
    </div>
  );
}
