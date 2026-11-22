import { AxiosError } from "axios";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import apiClient, { setUnauthorizedHandler, toApiError } from "./client";
import { setCsrfToken } from "./csrf";

const respond =
  (status, data = {}, headers = {}) =>
  (config) => {
    const response = { status, data, headers, config, statusText: "" };
    if (status >= 400) {
      return Promise.reject(new AxiosError("Request failed", "ERR_BAD_REQUEST", config, null, response));
    }
    return Promise.resolve(response);
  };

describe("api client", () => {
  const original = apiClient.defaults.adapter;
  beforeEach(() => setCsrfToken(null));
  afterEach(() => {
    apiClient.defaults.adapter = original;
    setUnauthorizedHandler(null);
  });

  it("sends cookies and never reads a token from localStorage", async () => {
    window.localStorage.setItem("nisf_access_token", "should-be-ignored");
    let seen;
    apiClient.defaults.adapter = (config) => {
      seen = config;
      return respond(200)(config);
    };
    await apiClient.get("/api/v1/history");
    expect(apiClient.defaults.withCredentials).toBe(true);
    expect(seen.headers.Authorization).toBeUndefined();
  });

  it("adds the CSRF header on unsafe methods only", async () => {
    setCsrfToken("csrf-123");
    const headers = {};
    apiClient.defaults.adapter = (config) => {
      headers[config.method] = config.headers["X-CSRF-Token"];
      return respond(200)(config);
    };
    await apiClient.post("/api/v1/optimize", {});
    await apiClient.delete("/api/v1/x");
    await apiClient.get("/api/v1/history");
    expect(headers.post).toBe("csrf-123");
    expect(headers.delete).toBe("csrf-123");
    expect(headers.get).toBeUndefined();
  });

  it("omits the CSRF header when no token is held", async () => {
    let seen;
    apiClient.defaults.adapter = (config) => {
      seen = config;
      return respond(200)(config);
    };
    await apiClient.post("/api/v1/optimize", {});
    expect(seen.headers["X-CSRF-Token"]).toBeUndefined();
  });

  it("calls the unauthorized handler on a 401 from a protected endpoint", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    apiClient.defaults.adapter = respond(401, { error: { code: "unauthorized", message: "Authentication required." } });
    await expect(apiClient.get("/api/v1/history")).rejects.toMatchObject({ status: 401, code: "unauthorized" });
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("does not treat auth-endpoint 401s (wrong password, not signed in yet) as session expiry", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    apiClient.defaults.adapter = respond(401, { error: { message: "Invalid email or password." } });
    await expect(apiClient.post("/api/v1/auth/login", {})).rejects.toMatchObject({
      message: "Invalid email or password.",
    });
    await expect(apiClient.get("/api/v1/auth/me")).rejects.toBeTruthy();
    expect(handler).not.toHaveBeenCalled();
  });

  it("does not call the handler for other error statuses", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    apiClient.defaults.adapter = respond(500, {
      error: { code: "internal_error", message: "Internal server error", request_id: "r-1" },
    });
    await expect(apiClient.get("/api/v1/history")).rejects.toMatchObject({ status: 500, requestId: "r-1" });
    expect(handler).not.toHaveBeenCalled();
  });

  it("normalises the backend error envelope, validation details and rate-limit headers", () => {
    const make = (status, data, headers) => ({ response: { status, data, headers }, message: "fallback" });
    expect(toApiError(make(404, { error: { code: "not_found", message: "Job x was not found" } })).message).toBe(
      "Job x was not found",
    );
    const validation = toApiError(
      make(422, {
        error: {
          code: "validation_error",
          message: "Invalid payload",
          details: [{ msg: "String should have at least 8 characters" }],
        },
      }),
    );
    expect(validation.message).toBe("String should have at least 8 characters");
    expect(
      toApiError(make(429, { error: { code: "rate_limit_exceeded", message: "slow down" } }, { "retry-after": "12" }))
        .retryAfter,
    ).toBe(12);
    expect(toApiError(make(400, { detail: "legacy detail" })).message).toBe("legacy detail");
    expect(toApiError(make(400, { detail: [{ msg: "a" }, { msg: "b" }] })).message).toBe("a, b");
    expect(toApiError({ message: "Network Error" }).message).toBe("Network Error");
  });
});
