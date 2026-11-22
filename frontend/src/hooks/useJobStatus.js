import { useEffect, useRef, useState } from "react";
import { getJobStatus } from "../api/jobsApi";
import { useJobStore } from "../store/jobStore";
import { TERMINAL_STATUSES } from "../utils/constants";

export const POLL_BASE_MS = 1000;
export const POLL_MAX_MS = 8000;
export const POLL_BACKOFF = 1.6;
export const MAX_WAIT_MS = 10 * 60 * 1000; // generous: the backend enforces its own per-job limit
export const MAX_CONSECUTIVE_ERRORS = 5;

const EMPTY_PROGRESS = { iteration: 0, totalIterations: 0, percent: 0, stage: "" };

export const formatStatusError = (err) => {
  if (err?.status === 404) return "This optimization job could not be found.";
  if (err?.status === 429 || err?.code === "rate_limit_exceeded") {
    return "Status polling is being rate limited. Please wait a moment and try again.";
  }
  if (/network error|timeout|failed to fetch/i.test(err?.message || "")) {
    return "The backend is offline or not responding.";
  }
  return err?.message || "Unable to fetch job status.";
};

const isFatal = (err) => [401, 403, 404].includes(err?.status);

/**
 * Polls a job's status with exponential backoff.
 * - stops on terminal states, fatal errors and unmount
 * - pauses while the tab is hidden and resumes (immediately) when it becomes visible
 * - the delay resets to the base whenever progress moves, and grows while nothing changes
 */
export function useJobStatus(jobId) {
  const setCurrentJobStatus = useJobStore((state) => state.setCurrentJobStatus);
  const [status, setStatus] = useState("");
  const [progress, setProgress] = useState(EMPTY_PROGRESS);
  const [loading, setLoading] = useState(Boolean(jobId));
  const [error, setError] = useState("");
  const [timedOut, setTimedOut] = useState(false);
  const setStatusRef = useRef(setCurrentJobStatus);
  setStatusRef.current = setCurrentJobStatus;

  useEffect(() => {
    if (!jobId) {
      setError("Missing job_id. Start an optimization job first.");
      setLoading(false);
      setTimedOut(false);
      return undefined;
    }

    let active = true;
    let timer = null;
    let delay = POLL_BASE_MS;
    let failures = 0;
    let lastSignature = "";
    const startedAt = Date.now();

    const stop = () => {
      active = false;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };

    const schedule = () => {
      clearTimeout(timer);
      if (!active || document.hidden) return; // resumed by the visibility listener
      timer = setTimeout(poll, delay);
    };

    async function poll() {
      if (!active) return;
      if (Date.now() - startedAt >= MAX_WAIT_MS) {
        setTimedOut(true);
        setError("Optimization is taking too long. Please check History later or start a new job.");
        setLoading(false);
        stop();
        return;
      }
      try {
        const data = await getJobStatus(jobId);
        if (!active) return;
        const nextStatus = data?.status || data?.job_status || "";
        const nextProgress = {
          iteration: data?.iteration ?? 0,
          totalIterations: data?.total_iterations ?? 0,
          percent: Number(data?.percent ?? 0),
          stage: data?.stage || nextStatus,
        };
        setStatus(nextStatus);
        setProgress(nextProgress);
        setStatusRef.current(nextStatus);
        setTimedOut(false);
        setError(data?.error && nextStatus === "failed" ? data.error : "");
        failures = 0;
        if (TERMINAL_STATUSES.includes(nextStatus)) {
          setLoading(false);
          stop();
          return;
        }
        setLoading(true);
        const signature = `${nextStatus}|${nextProgress.percent}`;
        delay = signature !== lastSignature ? POLL_BASE_MS : Math.min(POLL_MAX_MS, Math.round(delay * POLL_BACKOFF));
        lastSignature = signature;
        schedule();
      } catch (err) {
        if (!active) return;
        failures += 1;
        if (isFatal(err) || failures >= MAX_CONSECUTIVE_ERRORS) {
          setError(formatStatusError(err));
          setLoading(false);
          stop();
          return;
        }
        delay = Math.min(POLL_MAX_MS, Math.round(delay * POLL_BACKOFF));
        schedule();
      }
    }

    function onVisibility() {
      if (!active) return;
      if (document.hidden) {
        clearTimeout(timer);
      } else {
        delay = POLL_BASE_MS;
        clearTimeout(timer);
        poll(); // catch up right away after the tab returns
      }
    }

    document.addEventListener("visibilitychange", onVisibility);
    poll();
    return stop;
  }, [jobId]);

  return { status, progress, loading, error, timedOut };
}
