import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import * as authApi from "../api/authApi";
import { setUnauthorizedHandler } from "../api/client";
import { setCsrfToken } from "../api/csrf";
import { setHistoryOwner } from "../utils/jobHistory";
import { buildLoginUrl, DEFAULT_AFTER_LOGIN, readNext } from "../utils/returnUrl";

const AuthContext = createContext(null);
const SESSION_EXPIRED = "Your session expired. Please sign in again.";

// The session is an httpOnly cookie managed by the backend, so nothing secret is kept in JS-visible
// storage. Only the user profile (in memory) and the CSRF token (in memory) are held here.
export function AuthProvider({ children }) {
  const navigate = useNavigate();
  const location = useLocation();
  const locationRef = useRef(location);
  locationRef.current = location;

  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authEnabled, setAuthEnabled] = useState(true);
  const [sessionMessage, setSessionMessage] = useState("");

  const applySession = useCallback((payload) => {
    setCsrfToken(payload.csrf_token);
    setHistoryOwner((payload.user ?? payload).id);
    setUser(payload.user ?? payload);
  }, []);

  const clearSession = useCallback(() => {
    setCsrfToken(null);
    setHistoryOwner(null);
    setUser(null);
  }, []);

  const loadCurrentUser = useCallback(async () => {
    setLoading(true);
    try {
      const config = await authApi.getAuthConfig();
      setAuthEnabled(config.auth_enabled);
      const me = await authApi.getMe();
      setCsrfToken(me.csrf_token);
      setHistoryOwner(me.id);
      setUser({ id: me.id, email: me.email, name: me.name });
    } catch {
      clearSession(); // not signed in (401) or backend unreachable
    } finally {
      setLoading(false);
    }
  }, [clearSession]);

  useEffect(() => {
    loadCurrentUser();
  }, [loadCurrentUser]);

  // Any 401 from a protected API call: drop the session and go to /login?next=<where I was>.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearSession();
      setSessionMessage(SESSION_EXPIRED);
      navigate(buildLoginUrl(locationRef.current), { replace: true });
    });
    return () => setUnauthorizedHandler(null);
  }, [clearSession, navigate]);

  const completeLogin = useCallback(
    (response) => {
      applySession(response);
      setSessionMessage("");
      navigate(readNext(locationRef.current.search) || DEFAULT_AFTER_LOGIN, { replace: true });
    },
    [applySession, navigate],
  );

  const login = useCallback(async (payload) => completeLogin(await authApi.login(payload)), [completeLogin]);
  const register = useCallback(async (payload) => completeLogin(await authApi.register(payload)), [completeLogin]);

  const logout = useCallback(async () => {
    try {
      await authApi.logout(); // clears the httpOnly cookies server-side
    } catch {
      // Even if the call fails, forget the local session.
    }
    clearSession();
    navigate("/login", { replace: true });
  }, [clearSession, navigate]);

  const value = useMemo(
    () => ({
      user,
      authEnabled,
      sessionMessage,
      loading,
      isAuthenticated: Boolean(user) || !authEnabled,
      login,
      register,
      logout,
      loadCurrentUser,
      clearSessionMessage: () => setSessionMessage(""),
    }),
    [authEnabled, loadCurrentUser, loading, login, logout, register, sessionMessage, user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return value;
}
