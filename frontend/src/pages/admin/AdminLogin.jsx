import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../../AuthContext";
import Logo from "../../components/Logo";
import ErrorList from "../../components/ErrorList";
import ForgotPasswordModal from "../../components/ForgotPasswordModal";

// Full-page admin sign-in (Figma). No sign-up here: admins are set up by PaySplit.
// "Forgot password?" opens the same reset pop-up as the main site (PRD FR-29).
export default function AdminLogin() {
  const { user, login, logout, loading } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);
  const update = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  if (loading) return <p className="page-loading">Loading…</p>;
  if (user?.role === "admin") return <Navigate to="/admin" replace />;

  async function submit(e) {
    e.preventDefault();
    setErrors([]);
    setBusy(true);
    try {
      const me = await login(form.email, form.password, false);
      if (me.role !== "admin") {
        logout();   // a normal user can't use the admin area
        setErrors(["This account doesn't have admin access. Use the main PaySplit login instead."]);
        return;
      }
      navigate("/admin");
    } catch (err) {
      setErrors(err.messages || ["Couldn't sign in."]);
    } finally {
      setBusy(false);
    }
  }

  // After a successful reset the person is logged in. Admins go straight to the admin area;
  // anyone else is logged out again here, because this page is only for admins.
  function afterReset(me) {
    setForgot(false);
    if (me?.role === "admin") {
      navigate("/admin");
      return;
    }
    logout();
    setErrors(["Your password was changed, but this account doesn't have admin access. Use the main PaySplit login instead."]);
  }

  return (
    <main className="admin-login">
      <section className="admin-login-art" aria-hidden="true">
        <Logo size={40} />
        <h2>PaySplit Admin</h2>
        <p>Manage users, verification reviews and test salary payments.</p>
      </section>
      <section className="admin-login-form">
        <form className="card" onSubmit={submit} noValidate>
          <h1>Admin sign in</h1>
          <p className="muted small">For PaySplit staff only.</p>
          <label className="field"><span>Email</span>
            <input type="email" value={form.email} onChange={update("email")} autoComplete="username" />
          </label>
          <label className="field"><span>Password</span>
            <input type="password" value={form.password} onChange={update("password")} autoComplete="current-password" />
          </label>
          <div className="login-options admin-forgot">
            <button type="button" className="link" onClick={() => { setErrors([]); setForgot(true); }}>
              Forgot password?
            </button>
          </div>
          <ErrorList errors={errors} />
          <button type="submit" className="btn-primary btn-block" disabled={busy || !form.email || !form.password}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
          <p className="muted tiny center"><a href="/">← Back to PaySplit</a></p>
        </form>
      </section>

      {forgot && (
        <ForgotPasswordModal
          initialEmail={form.email}
          onClose={() => setForgot(false)}
          onBackToLogin={() => setForgot(false)}
          onDone={afterReset}
        />
      )}
    </main>
  );
}
