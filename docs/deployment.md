# Deploy QuantEngine on Vercel and Render

Vercel serves Next.js. Render runs the existing FastAPI container and PostgreSQL. Deploy the optional private Upstox stream as a separate Render background worker. FastAPI can run on Vercel for request-driven apps, but this repository also uses a long-lived market worker and a container release command for migrations. Keeping the backend on a container host preserves those behaviors without making market data depend on a browser request. [Vercel FastAPI support](https://vercel.com/docs/frameworks/backend/fastapi) · [Render background workers](https://render.com/docs/background-workers)

## 1. Reserve the frontend domain

1. Import the existing GitHub repository in Vercel. Set the framework to **Next.js**, Root Directory to **apps/web**, Node.js to **22.x**, and leave the install, build and output settings at the Next.js defaults. Keep Fluid Compute enabled so the API gateway can use its 120-second function budget.
2. Choose the canonical Production domain shown under **Settings → Domains**, or add a custom domain. Use the final HTTPS origin everywhere below. A placeholder such as `https://YOUR-PROJECT.vercel.app` represents the final domain. Do not use a preview domain, trailing slash or path in the production origin. Wait to deploy until backend settings are ready, or redeploy once they are configured. [Vercel project settings](https://vercel.com/docs/project-configuration) · [Vercel domains](https://vercel.com/docs/domains)

## 2. Provision PostgreSQL and FastAPI

1. Create a Render PostgreSQL database and a Render **Docker Web Service**, in the same region. Use an always-on service sized to run your market and model workloads. Link the same repository, leave Root Directory blank and set Dockerfile Path to `infrastructure/api.Dockerfile` with the repository root as Docker build context.
2. Add the backend variables below in the Render dashboard. Use the database's internal URL for the service in the same region. Standard `postgresql://` URLs are normalized to the installed psycopg driver. For an external database, use the provider's recommended TLS connection parameters. The container runs `alembic upgrade head` before starting on Render's assigned port. Keep one API instance for the existing process-local rate limits and one migration runner. Add shared rate limiting and a separate migration release step before scaling out.
3. Add and verify a sending domain in Resend. Use an address on that domain and a domain-scoped **Sending access** key in Render. Disable click tracking on the transactional sending domain. Recovery and verification emails use the configured HTTPS frontend origin, and put single-use tokens in the URL fragment. The local `onboarding@resend.dev` sender is rejected in production. [Resend verified domains](https://resend.com/docs/dashboard/domains/introduction)
4. Deploy the API and check its HTTPS `/health` endpoint. It should report `database: postgresql`. All application routes require an authenticated gateway in production; `/health` is available to service health checks. Vercel cannot directly reach a Render-only private service, so use the public TLS Render web service with the shared gateway secret. [Render web services](https://render.com/docs/web-services)

| Render API variable | Value |
| --- | --- |
| `QUANTENGINE_DEPLOYMENT` | `production` |
| `QUANTENGINE_DATABASE_URL` | Managed PostgreSQL connection URL |
| `QUANTENGINE_PUBLIC_ORIGIN` | Canonical Vercel HTTPS origin. Used for verification, recovery and OAuth redirects |
| `QUANTENGINE_ORIGINS` | The same HTTPS origin. Additional exact origins must be intentional |
| `QUANTENGINE_SECURE_COOKIE` | `1` |
| `QUANTENGINE_PROXY_SECRET` | A random secret of at least 32 characters, generated locally with `openssl rand -hex 32`. Share this value only with the Vercel server-side environment |
| `QUANTENGINE_RESEND_API_KEY` | Resend sending key scoped to the verified domain |
| `QUANTENGINE_RESEND_FROM` | `QuantEngine AI <accounts@YOUR-VERIFIED-DOMAIN>` |

OAuth is optional. If used, register the exact frontend callbacks `/api/auth/oauth/google/callback` and `/api/auth/oauth/github/callback` with the respective providers and set their client IDs and secrets on Render.

## 3. Connect Vercel to the backend

In **Settings → Environment Variables**, set these for **Production**, then deploy or redeploy. Leave backend credentials, Resend and Upstox keys in Render. Use separate origins, database and provider settings before enabling public Preview deployments. [Vercel environment variables](https://vercel.com/docs/environment-variables)

| Vercel variable | Value |
| --- | --- |
| `QUANTENGINE_DEPLOYMENT` | `production` |
| `QUANTENGINE_API_URL` | The Render API's HTTPS origin, with no path or credentials |
| `QUANTENGINE_PROXY_SECRET` | The same gateway secret as the Render API. Mark it Sensitive |

The Next.js server proxies browser requests under `/api/*` and forwards backend cookies and redirects. The browser never needs Render cookies or cross-origin credentials. Mutation requests still require the application header and an allowed browser Origin. Login and logout use host-only Secure, HttpOnly and SameSite=Lax cookies. Keep the app on one public hostname so bookmarked pages and email links share the same session.

## 4. Optional private market data

Configure authorized Upstox credentials on the API and the worker, using the same managed PostgreSQL database. On Render create a Docker **Background Worker** from the same Dockerfile and override its command with `python -m quantengine.market_worker`. Start it after the API migrations complete. Keep a single worker and the existing owner-only rules. For a fresh hosted database, create the owner's account first and configure its workspace ID separately. To retain existing users, balances or research, restore the private local PostgreSQL backup to the hosted database before opening the site to users. Credentials in a local `.env` do not migrate with the database.

## 5. Verify the hosted site

- Open the deployed frontend and its `/api/health` path. Check that a direct request to the Render application's `/auth/integrations` endpoint is rejected outside the gateway.
- Register a throwaway account. Open the verification email on a phone. Check that the link uses the Vercel HTTPS origin, then sign in and confirm the dashboard opens.
- Test forgot password, one-use reset, password change, login with the replacement password and rejection of the prior password. Check session persistence after a reload, session revocation after reset, and an authenticated API call. Repeat on a physical iPhone and Android phone before inviting users.
- Check the research, prediction and paper-trading pages. Confirm the optional market worker is alive and licensed market data stays restricted to the configured owner. Check model response times against your Vercel Function duration and backend capacity. [Vercel Function duration](https://vercel.com/docs/functions/configuring-functions/duration)

Local development still supports loopback URLs. These links work on the same device that runs the app. For phones, use the deployed HTTPS site or a trusted HTTPS development origin that the phone can reach. Use the same origin in the browser and in Resend-generated links. Keep the local `.env` out of Git and avoid opening the local API directly to the public internet.

### Restricted demo while email is unavailable

Set `QUANTENGINE_RESTRICTED_DEMO=1` on the API to disable public registration, social sign-in, password recovery and email verification. The API still requires PostgreSQL, a shared gateway secret, secure cookies and the canonical HTTPS frontend origin. Password sign-in is limited to operator-provisioned accounts with `restricted_demo_access: true` in their server-side profile. The dashboard also requires a provisioned account in this mode. Previously issued anonymous cookies are rejected. Keep credentials private and preserve the existing database and account IDs during the release.

Once the Resend sender is verified, configure the full production email settings and remove `QUANTENGINE_RESTRICTED_DEMO` to reopen registration and email workflows.


### Releasing compulsory authentication

Deploy the FastAPI and Vercel revisions from the same approved branch. Enable public signup only after the Render service has a verified `QUANTENGINE_RESEND_FROM` and a sending-only `QUANTENGINE_RESEND_API_KEY`. Set `QUANTENGINE_PUBLIC_ORIGIN` to the canonical Vercel HTTPS origin and include it in `QUANTENGINE_ORIGINS`. Clear `QUANTENGINE_RESTRICTED_DEMO` only once email verification and password recovery can be tested with a controlled mailbox. Keep the same gateway secret on Render and Vercel and retain `QUANTENGINE_SECURE_COOKIE=1` on Render. This release uses the existing database schema.

Before promoting, check that signed-out dashboard navigation redirects to login, protected API calls return 401, and old anonymous sessions cannot read the workspace. With a test account, sign in, reload the dashboard, verify signup and password recovery if enabled, and confirm the paper portfolio survives logout and sign-in. Authenticate the Render CLI to inspect service startup and request logs when recording cold and warm timings.

### Maintenance releases with the existing login configuration

For a release focused on startup and performance, keep the current Render authentication environment. When the live site is restricted to provisioned accounts, retain `QUANTENGINE_RESTRICTED_DEMO=1`. Existing accounts can continue signing in with their current credentials. Domain and email setup can be completed separately.

After approval, deploy the same release revision to Render and Vercel and keep their existing database URL, gateway secret and public HTTPS origin. Verify health through the Vercel gateway. Test login, logout, session persistence, both dashboard modes and a read-only paper-wallet request with a provisioned account. Record cold and warm timings separately. Render can spin down while idle, so the site surfaces a connecting state and a retry without treating an unavailable session check as authenticated. [Render free service idle behavior](https://render.com/docs/free#spinning-down-on-idle)
