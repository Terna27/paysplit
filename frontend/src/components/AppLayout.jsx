import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import { useApi } from "../hooks/useApi";
import Logo from "./Logo";
import Popover from "./Popover";
import ProfileCard from "./ProfileCard";
import Avatar from "./Avatar";
import OnboardingPanel from "./OnboardingPanel";
import SignOutConfirm from "./SignOutConfirm";
import NotificationsPanel from "./NotificationsPanel";
import { BellIcon, SearchIcon } from "./Icons";

// The frame around every logged-in page (Figma top bar): logo, tabs, search, bell, photo + name
export default function AppLayout() {
  const { user, logout, reloadUser } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [panel, setPanel] = useState(null);   // "profile" | "signout" | "notifications" | null
  const notifications = useApi("/api/notifications");
  // In-app alerts can be turned off in Profile & Settings: then there's no red count (the list is still there)
  const unread = user.notifyInApp === false ? 0 : notifications.data?.unreadCount || 0;

  // Check for new notifications every 30 seconds, so news (like being made an admin) shows up quickly
  const { reload: reloadNotifications } = notifications;
  useEffect(() => {
    const timer = setInterval(reloadNotifications, 30000);
    return () => clearInterval(timer);
  }, [reloadNotifications]);

  // A new "admin access" notification means my role changed: reload me, so the Admin tab appears (or goes)
  const roleChanged = (notifications.data?.items || []).some((n) => !n.read && n.type?.startsWith("role."));
  useEffect(() => {
    if (roleChanged) reloadUser();
  }, [roleChanged, reloadUser]);

  // Other screens can open a panel with openPanel(...) from panels.js
  useEffect(() => {
    const open = (e) => setPanel(e.detail);
    window.addEventListener("paysplit:open-panel", open);
    return () => window.removeEventListener("paysplit:open-panel", open);
  }, []);

  function signOut() {
    setPanel(null);
    logout();
    navigate("/");
  }

  const close = () => setPanel(null);

  return (
    <div className="app">
      <header className="topbar">
        <NavLink to="/dashboard" className="brand dark"><Logo /> <span>Paysplit</span></NavLink>
        <nav aria-label="Main" className="tabs">
          <NavLink to="/dashboard">Dashboard</NavLink>
          <NavLink to="/transactions">Transactions</NavLink>
          {/* Beneficiary pages live under "My Wallet" too */}
          <NavLink to="/wallets" className={({ isActive }) => (isActive || pathname.startsWith("/beneficiaries") ? "active" : "")}>My Wallet</NavLink>
          <NavLink to="/rules">Split Rules</NavLink>
          {user.role === "admin" && <NavLink to="/admin">Admin</NavLink>}
        </nav>
        <div className="user-menu">
          <button type="button" className="round-btn" onClick={() => navigate("/transactions")} aria-label="Search transactions">
            <SearchIcon />
          </button>
          <button type="button" className="round-btn" onClick={() => { notifications.reload(); setPanel("notifications"); }}
            aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}>
            <BellIcon />
            {unread > 0 && <span className="badge">{unread > 9 ? "9+" : unread}</span>}
          </button>
          <button type="button" className="user-chip" onClick={() => setPanel("profile")} aria-haspopup="dialog">
            <Avatar person={user} />
            <span className="user-name">{user.firstName}</span>
          </button>
        </div>
      </header>

      <main className="page">
        <Outlet />
      </main>

      {/* Until identity is verified, clicking your name shows what's left to do (Figma); afterwards, your profile card */}
      {panel === "profile" && user.kycStatus !== "approved" && user.onboarding && (
        <Popover label="Complete onboarding" onClose={close} wide>
          <OnboardingPanel onboarding={user.onboarding} onClose={close}
            onStartChecklist={() => navigate("/dashboard?setup=1")}
            onLogOut={() => setPanel("signout")} />
        </Popover>
      )}
      {panel === "profile" && (user.kycStatus === "approved" || !user.onboarding) && (
        <Popover label="Your account" onClose={close}>
          <ProfileCard user={user} onClose={close} onSignOut={() => setPanel("signout")}
            onViewProfile={() => { close(); navigate("/profile"); }} />
        </Popover>
      )}
      {panel === "signout" && (
        <Popover label="Sign out" onClose={close}>
          <SignOutConfirm onCancel={close} onConfirm={signOut} />
        </Popover>
      )}
      {panel === "notifications" && (
        <Popover label="Notifications" onClose={close} wide>
          <NotificationsPanel data={notifications.data} onClose={close} onChanged={notifications.reload} />
        </Popover>
      )}
    </div>
  );
}
