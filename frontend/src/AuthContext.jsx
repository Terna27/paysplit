import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, saveSession, clearSession, hasSession, isRemembered } from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);      // the logged-in user's profile, or null
  const [loading, setLoading] = useState(true);

  // Ask the API "who am I?"
  const loadMe = useCallback(async (requireUser = false) => {
    try {
      const me = await api("/api/me");
      setUser(me);
      return me;
    } catch (error) {
      clearSession();
      setUser(null);
      if (requireUser) throw error;
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  // When the app opens: if a session is saved, load the user
  useEffect(() => {
    if (hasSession()) loadMe();
    else setLoading(false);
  }, [loadMe]);

  const signup = (form) => api("/api/auth/signup", { method: "POST", body: form });
  const resendCode = (email) => api("/api/auth/resend-code", { method: "POST", body: { email } });

  async function verifyEmail(email, code) {
    const session = await api("/api/auth/verify-email", { method: "POST", body: { email, code } });
    saveSession(session, false);
    await loadMe();
  }

  async function login(email, password, remember) {
    const session = await api("/api/auth/login", { method: "POST", body: { email, password } });
    saveSession(session, remember);
    return loadMe(true);   // the user, so callers can check e.g. the role
  }

  // Forgot password: email a code, then use it to set a new password (which also logs you in)
  const requestPasswordReset = (email) => api("/api/auth/forgot-password", { method: "POST", body: { email } });

  async function resetPassword(form) {
    const session = await api("/api/auth/reset-password", { method: "POST", body: form });
    saveSession(session, false);
    return loadMe(true);   // the user, so the admin sign-in page can check the role
  }

  // Change password while logged in: the reply is a fresh session, so the user stays logged in
  async function changePassword(form) {
    const session = await api("/api/auth/change-password", { method: "POST", body: form });
    saveSession(session, isRemembered());
    await loadMe();
  }

  function logout() {
    api("/api/auth/logout", { method: "POST" }).catch(() => {});
    clearSession();
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, loading, signup, resendCode, verifyEmail, login, logout, requestPasswordReset, resetPassword, changePassword, reloadUser: loadMe }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
