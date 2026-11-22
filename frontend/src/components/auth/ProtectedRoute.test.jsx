import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import ProtectedRoute from "./ProtectedRoute";

const mockAuth = vi.fn();
vi.mock("../../context/AuthContext", () => ({ useAuth: () => mockAuth() }));

const LoginProbe = () => {
  const location = useLocation();
  return <div data-testid="login">{location.pathname + location.search}</div>;
};

const renderAt = (entry) =>
  render(
    <MemoryRouter initialEntries={[entry]}>
      <Routes>
        <Route path="/login" element={<LoginProbe />} />
        <Route element={<ProtectedRoute />}>
          <Route path="/history" element={<div>secret history</div>} />
          <Route path="/jobs/:id/result" element={<div>secret result</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );

describe("ProtectedRoute", () => {
  it("shows a loader while the session is being restored", () => {
    mockAuth.mockReturnValue({ loading: true, isAuthenticated: false });
    renderAt("/history");
    expect(screen.getByRole("status")).toHaveTextContent("Loading workspace");
    expect(screen.queryByText("secret history")).not.toBeInTheDocument();
  });

  it("redirects anonymous users to /login carrying the original URL", () => {
    mockAuth.mockReturnValue({ loading: false, isAuthenticated: false });
    renderAt("/jobs/42/result?tab=scores");
    expect(screen.getByTestId("login")).toHaveTextContent("/login?next=%2Fjobs%2F42%2Fresult%3Ftab%3Dscores");
    expect(screen.queryByText("secret result")).not.toBeInTheDocument();
  });

  it("renders the protected page for authenticated users", () => {
    mockAuth.mockReturnValue({ loading: false, isAuthenticated: true });
    renderAt("/history");
    expect(screen.getByText("secret history")).toBeInTheDocument();
  });
});
