# HTTP contracts

FastAPI serves the schema at `/openapi.json` and interactive reference at `/docs`. Pydantic request models live alongside handlers, and the typed web client lives in `apps/web/app/components/api.ts`. Binding generation is deferred until the response schemas are complete.
