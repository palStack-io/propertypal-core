# propertyPal Core — Backend

Flask + SQLAlchemy REST API for propertyPal Core (single user, single property).
For setup, configuration and Docker usage, see the [top-level README](../README.md).

## Local development

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export FLASK_APP=run.py
flask db upgrade
python run.py
```

Tests: `python -m pytest` (in-memory SQLite). Set `TEST_DATABASE_URL` to a throwaway Postgres
database to run them against Postgres.

Schema changes go in a new file under `migrations/versions/` (`flask db migrate -m "..."`, then
review it). The container runs every pending migration when it starts.

Environment variables are documented in [`../.env.example`](../.env.example).

## API groups

`/api/auth` · `/api/users` · `/api/properties` · `/api/property_photos` · `/api/documents` ·
`/api/maintenance` · `/api/maintenance/checklist` · `/api/contractors` · `/api/appliances` ·
`/api/projects` · `/api/finances` · `/api/settings` · `/api/integrations` · `/api/modules`

## Utility scripts

| Script | Purpose |
|--------|---------|
| `seed_demo_accounts.py` | Creates the demo accounts; runs on startup when `DEMO_MODE=true` |
