# QuantEngine development

Keep domain calculations in engines and API authorization in apps/api. Validate server inputs even when the browser validates them. Use Decimal for cash, explicit provenance for market data, and chronological evaluation for model research. Keep all execution virtual. Run backend tests, Ruff, TypeScript, frontend tests, and the production build before committing.

Keep private uploads and historical-model results scoped to account IDs. Use the public instrument master for metadata only. Never treat a symbol listing as verified price coverage, or fall back to synthetic prices for a historical request. Disclose extraction date, observation time and adjustment basis limitations.

Fit transforms and calibration on chronological partitions only. Purge overlapping outcomes and keep the forward distribution private until independent review. When adding a provider, use controlled fixtures and never put tokens, licensed candles or private exports in Git.
