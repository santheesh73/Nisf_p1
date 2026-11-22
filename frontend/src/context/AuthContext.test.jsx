import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as authApi from "../api/authApi";
import apiClient from "../api/client";
import { getCsrfToken, setCsrfToken } from "../api/csrf";
import { AuthProvider, useAuth } from "./AuthContext";

vi.mock("../api/authApi");

const USER = { id: "u1", email: "ada@example.com", name: "Ada" };

function Probe() {
  const auth = useAuth();
  const location = useLocation();
  return (
    <div>
      <div data-testid="loading">{String(auth.loading)}</div>
      <div data-testid="authed">{String(auth.isAuthenticated)}</div>
      <div data-testid="user">{auth.user?.email || "none"}</div>
      <div data-testid="message">{auth.sessionMessage}</div>
      <div data-testid="location">{location.pathname + location.search}</div>
      <button onClick={() => auth.login({ email: "ada@example.com", password: "pw" })}>login</button>
      <button onClick={() => auth.logout()}>logout</button>
    </div>
  );
}

const renderAuth = (initialEntry = "/") =>
  render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <Routes>
          <Route path="*" element={<Probe />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );

beforeEach(() => {
  vi.resetAllMocks();
  setCsrfToken(null);
  authApi.getAuthConfig.mockResolvedValue({ auth_enabled: true, local_dev_mode: false });
});

describe("AuthContext", () => {
  it("restores the session from the cookie via /auth/me and keeps the CSRF token in memory", async () => {
    authApi.getMe.mockResolvedValue({ ...USER, csrf_token: "csrf-1" });
    renderAuth();
    await waitFor(() => expect(screen.getByTestId("loading")).toHaveTextContent("false"));
    expect(screen.getByTestId("user")).toHaveTextContent("ada@example.com");
    expect(getCsrfToken()).toBe("csrf-1");
    expect(window.localStorage.length).toBe(0); // nothing sensitive in storage
  });

  it("is signed out when /auth/me answers 401", async () => {
    authApi.getMe.mockRejectedValue({ status: 401 });
    renderAuth();
    await waitFor(() => expect(screen.getByTestId("loading")).toHaveTextContent("false"));
    expect(screen.getByTestId("authed")).toHaveTextContent("false");
  });

  it("treats auth-disabled local mode as authenticated", async () => {
    authApi.getAuthConfig.mockResolvedValue({ auth_enabled: false, local_dev_mode: true });
    authApi.getMe.mockResolvedValue({ id: "dev", email: "local-dev@nisf.dev", name: "Dev", csrf_token: null });
    renderAuth();
    await waitFor(() => expect(screen.getByTestId("authed")).toHaveTextContent("true"));
  });

  it("login stores no JWT in localStorage and returns to the ?next= page", async () => {
    authApi.getMe.mockRejectedValue({ status: 401 });
    authApi.login.mockResolvedValue({ user: USER, access_token: "SECRET.JWT.VALUE", csrf_token: "csrf-2" });
    renderAuth("/login?next=%2Fhistory");
    await waitFor(() => expect(screen.getByTestId("loading")).toHaveTextContent("false"));
    await userEvent.click(screen.getByText("login"));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/history"));
    expect(screen.getByTestId("user")).toHaveTextContent("ada@example.com");
    expect(getCsrfToken()).toBe("csrf-2");
    expect(JSON.stringify({ ...window.localStorage })).not.toContain("SECRET.JWT.VALUE");
    expect(window.localStorage.getItem("nisf_access_token")).toBeNull();
  });

  it("login without ?next= goes to the default page", async () => {
    authApi.getMe.mockRejectedValue({ status: 401 });
    authApi.login.mockResolvedValue({ user: USER, access_token: "t", csrf_token: "c" });
    renderAuth("/login");
    await waitFor(() => expect(screen.getByTestId("loading")).toHaveTextContent("false"));
    await userEvent.click(screen.getByText("login"));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/generate/text"));
  });

  it("ignores an unsafe ?next= target", async () => {
    authApi.getMe.mockRejectedValue({ status: 401 });
    authApi.login.mockResolvedValue({ user: USER, access_token: "t", csrf_token: "c" });
    renderAuth("/login?next=https%3A%2F%2Fevil.example");
    await waitFor(() => expect(screen.getByTestId("loading")).toHaveTextContent("false"));
    await userEvent.click(screen.getByText("login"));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/generate/text"));
  });

  it("logout calls the API, clears state and goes to /login even if the call fails", async () => {
    authApi.getMe.mockResolvedValue({ ...USER, csrf_token: "csrf-1" });
    authApi.logout.mockRejectedValue(new Error("network"));
    renderAuth("/history");
    await waitFor(() => expect(screen.getByTestId("user")).toHaveTextContent("ada@example.com"));
    await userEvent.click(screen.getByText("logout"));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/login"));
    expect(screen.getByTestId("user")).toHaveTextContent("none");
    expect(getCsrfToken()).toBeNull();
  });

  it("a 401 from any protected call redirects to /login?next=<current page> with a message", async () => {
    authApi.getMe.mockResolvedValue({ ...USER, csrf_token: "csrf-1" });
    renderAuth("/jobs/abc/result");
    await waitFor(() => expect(screen.getByTestId("user")).toHaveTextContent("ada@example.com"));

    const original = apiClient.defaults.adapter;
    apiClient.defaults.adapter = (config) =>
      Promise.reject(
        Object.assign(new Error("unauthorized"), { config, response: { status: 401, data: {}, headers: {} } }),
      );
    await act(async () => {
      await apiClient.get("/api/v1/jobs/abc/result").catch(() => {});
    });
    apiClient.defaults.adapter = original;

    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/login?next=%2Fjobs%2Fabc%2Fresult"));
    expect(screen.getByTestId("user")).toHaveTextContent("none");
    expect(screen.getByTestId("message")).toHaveTextContent("session expired");
  });

  it("useAuth outside the provider throws a helpful error", () => {
    const Broken = () => {
      useAuth();
      return null;
    };
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<Broken />)).toThrow(/within AuthProvider/);
    spy.mockRestore();
  });
});
