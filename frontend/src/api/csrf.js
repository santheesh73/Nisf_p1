// The CSRF token lives in memory only (never localStorage). It is echoed in the X-CSRF-Token header
// for state-changing requests; the session itself travels in an httpOnly cookie the page cannot read.
let csrfToken = null;

export const setCsrfToken = (token) => {
  csrfToken = token || null;
};

export const getCsrfToken = () => csrfToken;
