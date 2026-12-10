# Deployment preparation

The frontend can build on Vercel with project root `apps/web`, a Node 22 runtime and `npm run build`. Set `QUANTENGINE_API_URL` to the HTTPS container backend before building so that Next.js proxies `/api/*`. The FastAPI container remains a separate service. Set `PORT` if the backend platform supplies a container listening port.

For a hosted backend, set `QUANTENGINE_DATABASE_URL` to a PostgreSQL URL with the appropriate TLS parameters and provider credentials. Supply `QUANTENGINE_ORIGINS` as a comma-separated list of exact permitted frontend origins and set `QUANTENGINE_SECURE_COOKIE=1` when served over HTTPS. Run `alembic upgrade head` as a release step before starting multiple API replicas. Check `/health` for routing and readiness. Use platform-managed secrets. The app relies on the browser using the same public frontend origin for application API requests.

The Docker Compose example binds both services to localhost. Use a long URL-safe randomly generated value for `QUANTENGINE_POSTGRES_PASSWORD`. Provision Redis-backed rate limiting and background execution, secure production identity recovery, observability, administrative controls, and data licensing before a public production release. Actual market recommendations remain disabled. No public deployment has been provisioned.
