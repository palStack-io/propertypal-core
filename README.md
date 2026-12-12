<p align="center">
  <img src="docs/brand/propertypal-mark.png" width="112" alt="The propertyPal mark">
</p>

<h1 align="center">propertyPal</h1>

<p align="center">
  <strong>Everything about your home, in one place you own.</strong><br>
  Maintenance, appliances and warranties, documents, projects and what the house costs, on your own server.
</p>

<p align="center">
  <a href="LICENSE"><img alt="license: AGPL-3.0-only" src="https://img.shields.io/badge/license-AGPL--3.0--only-3B8CF6"></a>
  <a href="https://github.com/orgs/palStack-io/packages?repo_name=propertypal-core"><img alt="images: ghcr.io" src="https://img.shields.io/badge/images-ghcr.io-555"></a>
  <a href="docs/HOME_ASSISTANT_INTEGRATION.md"><img alt="works with: Home Assistant" src="https://img.shields.io/badge/works%20with-Home%20Assistant-555"></a>
  <a href="https://discord.gg/mcgcp7RdYs"><img alt="chat: Discord" src="https://img.shields.io/badge/chat-Discord-555"></a>
</p>

<p align="center">
  <a href="https://propertydemo.palstack.io"><img alt="Try the hosted demo" src="https://img.shields.io/badge/Try%20the%20hosted%20demo-propertydemo-3B8CF6?style=for-the-badge"></a>
  &nbsp;
  <a href="#quick-start"><img alt="Self-host it" src="https://img.shields.io/badge/Self--host%20it-Docker-3B8CF6?style=for-the-badge"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &middot;
  <a href="https://palstack.io/propertypal/docs">Documentation</a> &middot;
  <a href="https://palstack.io/propertypal">Website</a> &middot;
  <a href="https://palstack.io">palStack.io</a>
</p>

<p align="center">
  <img src="docs/screenshots/dashboard-light.png" alt="The dashboard: the home, its photo, this season's checklist, what the house cost this month and the maintenance coming up" width="900">
</p>

propertyPal is a home manager you run on your own server. Keep the maintenance schedule, appliance warranties,
documents, projects and what the house costs you in one place. No analytics, no tracking, no AI, and nothing about
your home is sent to us.

This repository is **propertyPal Core**: open source (AGPL-3.0-only) and free to self-host.

> [!WARNING]
> **propertyPal is under active development.** Features, APIs and the database schema still change. Back up your
> data before upgrading.

## Quick start

Three commands. Nothing to build: the compose file pulls prebuilt images for `amd64` and `arm64`. You need Docker
with the Compose plugin and about 1 GB of RAM.

```bash
git clone https://github.com/palStack-io/propertypal-core.git && cd propertypal-core
./scripts/setup-env.sh        # writes .env with generated secrets
docker compose up -d
```

Open **http://localhost** (give it a few seconds on the first start) and choose **Sign up**. The first account
becomes the admin, and the setup wizard asks for your home. After that, sign-up is closed unless you set
`ALLOW_REGISTRATION=true`; each further account gets its own separate home, not access to yours.

`setup-env.sh` generates real secrets, and writes `COMPOSE_FILE=docker-compose.ghcr.yml` so that
`docker compose` uses the prebuilt images. propertyPal **refuses to start** with empty or placeholder secrets, because
anyone could forge sign-in tokens with a published one.

To serve on another port, set `PORT` in `.env`. Before you open it to the internet, put it behind a reverse proxy
with HTTPS (Caddy, nginx, Traefik), set `FRONTEND_URL` to that address so email links work, add it to
`CORS_ALLOWED_ORIGINS`, and set `TRUSTED_PROXY_COUNT=2` (see [Configuration](#configuration)). After editing `.env`,
run `docker compose up -d` again.

**Upgrading:** `git pull && docker compose pull && docker compose up -d`. The database schema is updated on start,
and the log says what was done. Coming from an install made before December 2026? Read the next section first.

**Try it with sample accounts:** set `DEMO_MODE=true` in `.env` to create three demo accounts
(`demo@example.com`, password `Demo123!`) on a database with no accounts yet. Only for trying it out: never on a
server others can reach.

Other compose files: `docker-compose.yml` builds every service from this checkout (for development; set
`COMPOSE_FILE=docker-compose.yml` in `.env`), and `docker-compose.portainer.yml` is a single file for the Portainer
stack editor.

## Upgrading from an earlier version

Read this if you installed propertyPal Core before December 2026. See [CHANGELOG.md](CHANGELOG.md) for everything
that changed.

**Documents you uploaded are inside the old backend container, not in the uploads volume.** Recreating that
container (which `docker compose pull && docker compose up -d` does) deletes them. Copy them out first. Photos are
not affected.

Before you start:

- **Check your secrets.** `SECRET_KEY` and `JWT_SECRET_KEY` in `.env` must now be at least 32 random characters, not a
  placeholder, or the backend will not start. Generate each with `openssl rand -hex 32`. Keep `POSTGRES_PASSWORD` as
  it is: the database was created with it. Do not delete `.env` and run `setup-env.sh`, which would write a new one.
- **Know which compose file you run.** The steps below are for the prebuilt-image install from the earlier quick
  start (`docker-compose.yml` downloaded from `docker-compose.ghcr.yml`, Postgres 14). If your file is still named
  `docker-compose.ghcr.yml`, use that name in step 2. If you build from a clone with `docker-compose.yml`
  (Postgres 13) or use Portainer, read the notes after the steps first: do not download the file in step 2.

Run these in the folder with your compose file, in this order:

```bash
# 1. Copy uploaded documents out of the running backend, BEFORE anything else
mkdir -p rescued-documents
docker compose cp backend:/app/app/uploads/documents/. ./rescued-documents/

# 2. Get the new compose file and images
curl -fsSL -o docker-compose.yml https://raw.githubusercontent.com/palStack-io/propertypal-core/main/docker-compose.ghcr.yml
docker compose pull && docker compose up -d

# 3. Put the documents back, where they now live
docker compose cp ./rescued-documents/. backend:/app/uploads/documents/
docker compose exec backend chmod -R a+rX /app/uploads/documents
```

**From a clone, building with `docker-compose.yml`:** do step 1, then `git pull && docker compose up -d --build` in
place of step 2, then step 3. Stay on `docker-compose.yml`: it runs Postgres 13, and pointing that database at
`docker-compose.ghcr.yml` (Postgres 14) would stop it from starting.

**On Portainer:** copy the documents out with
`docker cp propertypal-backend:/app/app/uploads/documents/. ./rescued-documents/` (the container is
`propertypal-core-backend` if your stack came from `docker-compose.yml`). When you update the stack, keep your own
`POSTGRES_PASSWORD`, `SECRET_KEY` and `JWT_SECRET_KEY` values (32+ characters) instead of the `CHANGEME` lines, and
keep the Postgres version your stack started with. Then
`docker cp ./rescued-documents/. propertypal-backend:/app/uploads/documents/` and
`docker exec propertypal-backend chmod -R a+rX /app/uploads/documents`.

On the first start the backend records the schema version of your existing database (nothing is dropped), creates
any table an older version lacked, and points document records at their new location. Everyone is signed out once,
and password-reset or verification links sent before the upgrade no longer work: ask for a new one.

Keep the Postgres image your install started with. Each compose file pins a major version; moving to another one
needs a dump and restore, not a tag change.

## Core and hosted: what is in this repository

propertyPal Core is for **one home** per account: the person who runs it, their property, and everything about that
property. Other accounts, if you open sign-up, each keep their own home; there is no sharing between them.

| | propertyPal Core (this repository, self-hosted) | Hosted propertyPal (palstack.io) |
|---|---|---|
| Maintenance, seasonal checklists, contractors | Yes | Yes |
| Appliances and warranties, documents, photos | Yes | Yes |
| Projects, expenses, budget and reports | Yes | Yes |
| Home Assistant and API keys | Yes | Yes |
| Homes | One | Several |
| Renters and tenants | No | Yes |
| Paid modules | No | Yes |
| Phone app (iOS and Android) | One-time purchase, from January 2027 | Included |
| Where your data lives | Your server | palStack's servers |

The hosted edition also has a newer design. A catch-up that brings that design to Core is planned. The
[hosted demo](https://propertydemo.palstack.io) shows the hosted edition, not Core.

## What you get

- **Maintenance.** Requests with priority, due date and status, seasonal checklists, and a list of your contractors.
- **Appliances and warranties.** Make, model, serial, purchase date and how long the warranty has left.
- **Documents.** Upload and organise warranties, insurance, contracts and manuals.
- **Projects.** Home improvement projects with a budget, money spent and dates.
- **Expenses, budget and reports.** Log what the house costs by category, set a budget, and see where it went.
- **Photos** of the property, kept by date.
- **Home Assistant.** Show maintenance tasks as a sensor and create or close them from automations, with an API key;
  see [docs/HOME_ASSISTANT_INTEGRATION.md](docs/HOME_ASSISTANT_INTEGRATION.md).
- Light and dark themes.

<p align="center">
  <img src="docs/screenshots/maintenance-dark.png" alt="Maintenance requests with priority, status and due dates, in the dark theme" width="49%" />
  <img src="docs/screenshots/appliances-light.png" alt="Appliances with model, serial and how long each warranty has left" width="49%" />
</p>

More screenshots, in both themes, are in [docs/screenshots](docs/screenshots).

## Your data stays on your server

No analytics, no tracking, no AI, and nothing is sent to us. propertyPal does not call home or check for updates.

Two things leave your server, and only these: the web page loads its typefaces from Google Fonts (so Google sees the
visitor's IP address), and email goes through the SMTP server you set, if you set one. Your database and uploads
stay in Docker volumes on your machine.

If someone else runs your instance, they hold the database, the uploads and the mail server. That is true of any app
you do not host yourself; the difference is that you can read every line of this one.

## Configuration

Set these in `.env`.

| Variable | Default | What it does |
|---|---|---|
| `SECRET_KEY`, `JWT_SECRET_KEY` | none (required) | Sign sessions and tokens. 32+ random characters; placeholders are refused |
| `POSTGRES_PASSWORD` | `propertypal` if unset (`setup-env.sh` writes a random one) | Database password, fixed the first time Postgres starts |
| `PORT` | `80` | Port propertyPal is served on |
| `FRONTEND_URL` | `http://localhost` | Public address, used in email links |
| `ALLOW_REGISTRATION` | `false` | Let more people sign up after the first account |
| `SKIP_EMAIL_VERIFICATION` | `true` | Later accounts are signed in without confirming their email address. The first account never needs it. Set `false` once email works and sign-up is open |
| `TRUSTED_PROXY_COUNT` | `1` | Reverse proxies in front of the backend. `1` is the bundled nginx; set `2` behind Caddy, Traefik or a tunnel. Sign-in limits count per client address, so a wrong value either limits everyone together or lets a client choose its own address |
| `CORS_ALLOWED_ORIGINS` | `http://localhost,http://localhost:80` | Web addresses allowed to call the API from a browser. Add your public address |
| `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` | unset | SMTP account for verification and password-reset emails. With no sender and no username, no mail is sent |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USE_SSL` | `smtp.gmail.com`, `587`, `true`, `false` | SMTP server. Use `MAIL_USE_SSL=true` and `MAIL_USE_TLS=false` for port 465 |
| `DEMO_MODE` | `false` | Create sample accounts on start |

## Documentation

| Guide | What's in it |
|---|---|
| **[Upgrading](#upgrading-from-an-earlier-version)** | Moving an older install to this version |
| **[Changelog](CHANGELOG.md)** | What changed, and what to do about it |
| **[API integration](docs/API_INTEGRATION_GUIDE.md)** | API keys, scopes and the maintenance endpoints |
| **[Home Assistant](docs/HOME_ASSISTANT_INTEGRATION.md)** | Sensors, commands and automations, with [examples](docs/examples/home_assistant) |
| **[Backend](backend/README.md)** | Running the tests, and how database migrations work |
| **[Contributing](CONTRIBUTING.md)** | How to help |

How it is put together:

```
nginx        reverse proxy, serves the web app and uploaded files
├── backend  Flask + SQLAlchemy: REST API, JWT auth, file uploads, Alembic migrations
├── frontend React + Tailwind CSS
└── db       PostgreSQL
```

## Contributing

We are not taking code contributions for now; see [CONTRIBUTING.md](CONTRIBUTING.md). Bug reports, ideas and
questions are very welcome: open an [issue](https://github.com/palStack-io/propertypal-core/issues) or join us on
[Discord](https://discord.gg/mcgcp7RdYs).

Found a security problem? Please report it privately; see [SECURITY.md](https://github.com/palStack-io/.github/blob/main/SECURITY.md).

## Licence

propertyPal Core is licensed under the [GNU Affero General Public License, version 3 only](LICENSE) (`AGPL-3.0-only`).
You can use it for any purpose, change it and self-host it. If you run a modified version as a network service, you
must offer its users the source code of your version under the same licence.

If you cannot meet the AGPL's terms, palStack LLC offers a commercial licence: see [COMMERCIAL.md](COMMERCIAL.md).
The names and logos are not covered by the code licence: see [TRADEMARKS.md](TRADEMARKS.md).

Copyright (c) 2025-2026 palStack LLC.

## Contact

[Discord](https://discord.gg/mcgcp7RdYs) · [palstack.io](https://palstack.io) ·
[Issues](https://github.com/palStack-io/propertypal-core/issues)

<div align="center">
  <sub>Built by palStack. Everyday tools for food, money, home and friends.</sub>
</div>
