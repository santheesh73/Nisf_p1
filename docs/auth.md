# Authentication

- **Passwords:** bcrypt (cost 12) via the `bcrypt` library. Passwords are 8–72 bytes; longer values are rejected with a
  `422`, never silently truncated. Legacy `pbkdf2_sha256$…` hashes still verify and are re-hashed to bcrypt on login.
- **Tokens:** HS256/384/512 JWTs (`PyJWT`), algorithm allow-list, `exp` and `sub` required. `JWT_SECRET_KEY` is generated
  per process in `local`/`test` (with a warning) and **required (≥32 chars) in production**.
- **Browser sessions:** `/auth/login` and `/auth/register` set an `httpOnly`, `SameSite=Lax`, `Secure` (production) cookie
  `nisf_access` and a readable `nisf_csrf` cookie. State-changing requests authenticated by cookie must echo the CSRF
  value in `X-CSRF-Token` (double-submit). The SPA keeps the CSRF token in memory (from the login response or `/auth/me`);
  nothing sensitive is stored in `localStorage`. `/auth/logout` clears both cookies.
- **API clients:** `Authorization: Bearer <access_token>` (returned in the login body) works without CSRF.
- **Same-site requirement:** because cookies are `SameSite=Lax`, the SPA and API must share a site. The bundled nginx
  proxies `/api` to the backend; the Vite dev server does the same.
- **Brute force:** `/auth/login` and `/auth/register` are rate-limited per client IP (`AUTH_RATE_LIMIT_*`); unknown emails
  cost the same bcrypt work as known ones.
- **Ownership:** jobs, history and feedback are scoped to the owning `user_id`; foreign ids return `404`.
- **Logout revokes server-side:** every token carries a `jti`; `/auth/logout` puts it on a MongoDB denylist (TTL = token expiry), so a
  copied token stops working immediately. Other sessions of the same user stay valid.
- **Password policy:** 8-72 bytes, not a common password, not repeated/sequential characters, not containing your name or email;
  optional breached-password check (`PASSWORD_BREACH_CHECK=true`, k-anonymity, fails open).
- **Registration:** an existing email still gets a `409` (with a non-committal message and equalised timing). Fully hiding whether an
  account exists would need email verification.
- **Local development:** `AUTH_ENABLED=false` is allowed only outside production.
