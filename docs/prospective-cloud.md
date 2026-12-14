# Private prospective research worker

The Render job runs outside the web request path and persists its journal in a separate PostgreSQL database. Authorized market data and research model artifacts stay in a private S3 bucket. The API uses a separate read-only connection for the owner view. No trading endpoint, model promotion or production deployment is part of this setup.

## 1. Prepare the journal

Create a dedicated PostgreSQL database such as `quantengine_research` in an approved Neon project. Use a direct TLS connection for the worker. Its session advisory lock requires a direct connection, not a transaction pooler. In psql as the database owner, create ordinary isolated login roles and set strong passwords when prompted.

```sql
CREATE ROLE qe_shadow_writer LOGIN;
CREATE ROLE qe_shadow_reader LOGIN;
\password qe_shadow_writer
\password qe_shadow_reader
\i deploy/research-journal.sql
\i deploy/research-journal-grants.sql
```

If preserving the original local pre-open batch, import it **before** starting the cloud job. Set `QE_RESEARCH_OWNER_DSN` in a private local shell and run from the checkout root.

```bash
USER_STUDY_DIR="$HOME/Documents/Codex/quantengine-shadow-research"
PYTHONPATH=. .venv/bin/python -m scripts.import_shadow_journal "$USER_STUDY_DIR/journal.sqlite3"
```

The import is owner-only, requires an empty destination and marks the imported batches. Their immutable original issue times are retained alongside the new PostgreSQL receipt times. Future forecasts must be inserted with their batch before the cutoff, enforced by the PostgreSQL clock. The runtime roles cannot update, delete, truncate, or add rows to a previously committed batch. A database administrator can still alter schemas or restore backups. Operate the owner role separately and retain database backups and access logs.

## 2. Stage the private archive

Use a private AWS S3 general purpose bucket with Block Public Access enabled. Confirm provider permission to retain the authorized bars on this host before upload. Use a dedicated prefix such as `quantengine/shadow-v1`. In the S3 console, upload these five existing files from your private study directory to that exact prefix.

- `development.json`
- `original.json`
- `freeze.json`
- `market-base.json`
- `model.joblib`

Use a dedicated worker IAM principal. Grant `s3:ListBucket` limited by `s3:prefix` to the chosen prefix. Grant `s3:GetObject` on the five seed objects and `updates/*` under the prefix. Grant `s3:PutObject` only on `updates/*` and `challengers/*`. Exclude deletes, ACL changes, and writes to seed objects. Enable bucket versioning for recovery. The worker uses encrypted conditional writes and verifies pinned hashes before loading the frozen model.

## 3. Create the Render Cron Job

The Render cron job has a minimum monthly charge of $1, with compute and storage subject to billing. Create it only after approving costs. In Render select **New → Cron Job**, connect QUANTENGINE and choose the reviewed PR branch. Select **Docker**, repository root `.`, Dockerfile `deploy/Dockerfile.research`, and schedule `19 2,3,10,11 * * *` UTC. This runs at 07:49, 08:49, 15:49 and 16:49 IST. The provider's NSE calendar controls the actual signal and session boundaries. The after-close retry handles delayed daily candles.

Set these in the Render job's secret environment.

| Setting | Value |
| --- | --- |
| `QUANTENGINE_UPSTOX_ACCESS_TOKEN` | Authorized Upstox Analytics Token |
| `QE_RESEARCH_WRITER_DSN` | Direct TLS research DSN for `qe_shadow_writer` |
| `QE_RESEARCH_BUCKET` | Private S3 bucket name |
| `QE_RESEARCH_PREFIX` | Chosen prefix without leading slash |
| `AWS_DEFAULT_REGION` | Bucket region |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Dedicated worker IAM credentials |
| `QE_RESEARCH_FREEZE_SHA256` | SHA-256 of local `freeze.json` |
| `QE_RESEARCH_MODEL_SHA256` | SHA-256 of local `model.joblib` |
| `QE_RESEARCH_BASE_SHA256` | SHA-256 of local `market-base.json` |

Use `shasum -a 256` on the three local seed files. Start with a 2 GiB worker and review memory use on the first run. Trigger a run and check Render's Runs page and the database's `research_shadow.runs` table. Keep failure notifications enabled. Test an after-close run that appends real outcomes and a pre-open run that appends at most one session batch. Pause any local polling or LaunchAgent after cutover so a second, disconnected SQLite ledger cannot diverge. Rotate the provider token before expiry.

[Render cron setup and billing](https://render.com/docs/cronjobs) · [AWS bucket access controls](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html)

## 4. Vercel preview and validation

Deploy the reviewed branch of FastAPI to an approved preview backend and set `QE_RESEARCH_READER_DSN` there with the reader role's TLS DSN. Use the existing Upstox account-owner configuration. Point the Vercel **Preview** project's existing backend gateway settings at the preview API. Keep AWS credentials, the writer DSN and the seed artifacts off Vercel. The `/model-research` page uses the owner's authenticated gateway and always displays NO TRADE for this study. Follow the existing [deployment guide](deployment.md) for gateway and TLS settings.

Use real settled data to verify the private view before considering service promotion. Current policy requires at least 90 matured sessions with timely forecast batches, 100 resolved accepted forecasts, and accepted forecasts on at least 20 sessions. Paper P&L is realized in INR after the existing cost model. Empty accuracy and coverage denominators appear as unavailable. Model versions and resolved results are aggregated without returning instrument-level predictions to the browser.

## macOS fallback

On this Codex execution context, launchd rejects even a valid minimal LaunchAgent that runs only `/usr/bin/true`, and the system log explicitly refuses access while sandboxed. This isolates the failure to job registration in this execution context, before QuantEngine starts. The macOS log entry giving the specific launchd denial remains inaccessible. The QuantEngine plist passes validation.

From the Mac's regular logged-in Terminal, the command to load the already installed agent is

```bash
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.quantengine.catboost-shadow.plist"
launchctl print "gui/$(id -u)/com.quantengine.catboost-shadow"
```

Use either this local fallback or the cloud journal for future issuance. The local agent requires the Mac awake and logged in.
