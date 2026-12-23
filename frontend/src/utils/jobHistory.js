// Kept per account: people sharing a browser must not see each other's copy.
const PREFIX = "nisf_job_history";
let owner = null;

export const setHistoryOwner = (userId) => {
  owner = userId || null;
  localStorage.removeItem(PREFIX); // older versions kept one list for everybody
};

const historyKey = () => `${PREFIX}:${owner}`;

export const getJobHistory = () => {
  if (!owner) return [];
  try {
    const raw = localStorage.getItem(historyKey());
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
};

export const saveJobHistory = (jobs) => {
  if (!owner) return;
  localStorage.setItem(historyKey(), JSON.stringify(jobs));
};

export const addJobToHistory = (job) => {
  const jobs = getJobHistory();
  const exists = jobs.some((item) => item.job_id === job.job_id);
  if (exists) return;
  const next = [job, ...jobs].slice(0, 50);
  saveJobHistory(next);
};

export const updateJobInHistory = (jobId, updates) => {
  const jobs = getJobHistory();
  const next = jobs.map((job) =>
    job.job_id === jobId ? { ...job, ...updates, updated_at: new Date().toISOString() } : job,
  );
  saveJobHistory(next);
};

export const clearJobHistory = () => {
  if (owner) localStorage.removeItem(historyKey());
};
