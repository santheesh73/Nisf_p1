import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as jobsApi from "../api/jobsApi";
import { MAX_CONSECUTIVE_ERRORS, POLL_BACKOFF, POLL_BASE_MS, POLL_MAX_MS, useJobStatus } from "./useJobStatus";

vi.mock("../api/jobsApi");

const flush = () => act(async () => {});
const advance = async (ms) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};
const setHidden = (hidden) => {
  Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
  document.dispatchEvent(new Event("visibilitychange"));
};

const running = (percent = 10) => ({ status: "scoring", iteration: 1, total_iterations: 3, percent, stage: "scoring" });

beforeEach(() => {
  vi.useFakeTimers();
  vi.resetAllMocks();
  setHidden(false);
});
afterEach(() => {
  vi.useRealTimers();
});

describe("useJobStatus", () => {
  it("exposes real per-iteration progress from the backend", async () => {
    jobsApi.getJobStatus.mockResolvedValue({ ...running(42), iteration: 2 });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    expect(result.current.status).toBe("scoring");
    expect(result.current.progress).toEqual({ iteration: 2, totalIterations: 3, percent: 42, stage: "scoring" });
    expect(result.current.loading).toBe(true);
  });

  it("stops polling once the job reaches a terminal state", async () => {
    jobsApi.getJobStatus.mockResolvedValueOnce(running()).mockResolvedValue({ status: "completed", percent: 100 });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    await advance(POLL_BASE_MS);
    expect(result.current.status).toBe("completed");
    expect(result.current.loading).toBe(false);
    const calls = jobsApi.getJobStatus.mock.calls.length;
    await advance(60_000);
    expect(jobsApi.getJobStatus.mock.calls.length).toBe(calls);
  });

  it.each(["failed", "cancelled"])("treats %s as terminal", async (status) => {
    jobsApi.getJobStatus.mockResolvedValue({ status, error: "boom" });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    expect(result.current.loading).toBe(false);
    await advance(30_000);
    expect(jobsApi.getJobStatus).toHaveBeenCalledTimes(1);
  });

  it("backs off exponentially while nothing changes, capped at the maximum", async () => {
    jobsApi.getJobStatus.mockResolvedValue(running(10));
    renderHook(() => useJobStatus("job-1"));
    await flush(); // call 1 at t=0
    await advance(POLL_BASE_MS); // call 2 (progress unchanged -> delay grows)
    expect(jobsApi.getJobStatus).toHaveBeenCalledTimes(2);
    await advance(POLL_BASE_MS); // growing delay: not yet due
    expect(jobsApi.getJobStatus).toHaveBeenCalledTimes(2);
    await advance(Math.round(POLL_BASE_MS * POLL_BACKOFF) - POLL_BASE_MS);
    expect(jobsApi.getJobStatus).toHaveBeenCalledTimes(3);
    await advance(120_000);
    const before = jobsApi.getJobStatus.mock.calls.length;
    await advance(POLL_MAX_MS);
    expect(jobsApi.getJobStatus.mock.calls.length - before).toBe(1); // steady state = one poll per max interval
  });

  it("keeps the fast interval while progress keeps moving", async () => {
    let percent = 0;
    jobsApi.getJobStatus.mockImplementation(async () => running((percent += 5)));
    renderHook(() => useJobStatus("job-1"));
    await flush(); // call 1 at t=0
    await advance(POLL_BASE_MS * 5);
    expect(jobsApi.getJobStatus).toHaveBeenCalledTimes(6); // one per base interval, no back-off
  });

  it("pauses while the tab is hidden and catches up immediately when it returns", async () => {
    jobsApi.getJobStatus.mockResolvedValue(running());
    renderHook(() => useJobStatus("job-1"));
    await flush();
    act(() => setHidden(true));
    const whileHidden = jobsApi.getJobStatus.mock.calls.length;
    await advance(60_000);
    expect(jobsApi.getJobStatus.mock.calls.length).toBe(whileHidden);
    act(() => setHidden(false));
    await flush();
    expect(jobsApi.getJobStatus.mock.calls.length).toBe(whileHidden + 1);
  });

  it("cleans up on unmount: no polls and no state updates afterwards", async () => {
    jobsApi.getJobStatus.mockResolvedValue(running());
    const removeSpy = vi.spyOn(document, "removeEventListener");
    const { unmount } = renderHook(() => useJobStatus("job-1"));
    await flush();
    unmount();
    expect(removeSpy).toHaveBeenCalledWith("visibilitychange", expect.any(Function));
    const calls = jobsApi.getJobStatus.mock.calls.length;
    await advance(60_000);
    expect(jobsApi.getJobStatus.mock.calls.length).toBe(calls);
  });

  it("ignores a response that arrives after unmount", async () => {
    let resolve;
    jobsApi.getJobStatus.mockReturnValue(new Promise((r) => (resolve = r)));
    const { result, unmount } = renderHook(() => useJobStatus("job-1"));
    unmount();
    await act(async () => resolve({ status: "completed" }));
    expect(result.current.status).toBe("");
  });

  it("retries transient errors, then reports a friendly error after repeated failures", async () => {
    jobsApi.getJobStatus.mockRejectedValue({ message: "Network Error" });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    expect(result.current.error).toBe(""); // first failure is retried quietly
    await advance(POLL_MAX_MS * MAX_CONSECUTIVE_ERRORS);
    expect(result.current.error).toMatch(/offline or not responding/);
    expect(result.current.loading).toBe(false);
  });

  it("recovers when a transient error is followed by success", async () => {
    jobsApi.getJobStatus.mockRejectedValueOnce({ message: "Network Error" }).mockResolvedValue({ status: "completed" });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    await advance(POLL_MAX_MS);
    expect(result.current.status).toBe("completed");
    expect(result.current.error).toBe("");
  });

  it.each([
    [404, "could not be found"],
    [403, "Forbidden"],
  ])("stops immediately on fatal %i", async (status, text) => {
    jobsApi.getJobStatus.mockRejectedValue({ status, message: "Forbidden" });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    expect(result.current.error).toMatch(new RegExp(text));
    await advance(30_000);
    expect(jobsApi.getJobStatus).toHaveBeenCalledTimes(1);
  });

  it("explains rate limiting", async () => {
    jobsApi.getJobStatus.mockRejectedValue({ status: 429, code: "rate_limit_exceeded", message: "x" });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    await advance(POLL_MAX_MS * MAX_CONSECUTIVE_ERRORS);
    expect(result.current.error).toMatch(/rate limited/);
  });

  it("reports a missing job id", async () => {
    const { result } = renderHook(() => useJobStatus(undefined));
    await flush();
    expect(result.current.error).toMatch(/Missing job_id/);
    expect(jobsApi.getJobStatus).not.toHaveBeenCalled();
  });

  it("surfaces the backend error message for failed jobs", async () => {
    jobsApi.getJobStatus.mockResolvedValue({ status: "failed", error: "Job exceeded its time limit of 300s." });
    const { result } = renderHook(() => useJobStatus("job-1"));
    await flush();
    expect(result.current.error).toMatch(/time limit/);
  });
});
