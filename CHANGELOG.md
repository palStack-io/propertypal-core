# Changelog

All notable changes to propertyPal Core. Newest first.

## Unreleased: December 2026

### Upgrade now

This release fixes security problems in earlier versions of propertyPal Core. Everyone running Core should upgrade.
Follow [Upgrading from an earlier version](README.md#upgrading-from-an-earlier-version) in the README; the short
version:

- **Copy your uploaded documents out first.** Earlier versions kept documents inside the backend container, not in
  the uploads volume, so recreating the container deletes them. The README has the three commands. Photos are not
  affected.
- **Everyone is signed out once.** Sign-in sessions now end when the password changes, and the tokens issued before
  this release do not carry that check.
- **Password-reset and verification links sent before the upgrade stop working.** Ask for a new one.
- **Keep your Postgres version.** Each compose file pins a major version of Postgres (13 for `docker-compose.yml`,
  14 for `docker-compose.ghcr.yml`, 15 for `docker-compose.portainer.yml`). Moving between them needs a dump and
  restore.

### Security

- Files under `/uploads/` are served only from the uploads folder.
- Sign-in, sign-up, password reset, email verification and the account settings that check your password are rate
  limited per client address. Behind a second reverse proxy, set `TRUSTED_PROXY_COUNT=2`.
- Password-reset and email-verification tokens are stored hashed.
- New passwords must be at least 8 characters.
- Changing your password signs out every other session and returns new tokens to the device you used.
- Changing your account email asks for your current password.
- A changed account email is unconfirmed until its link is opened. With mail set up, the link goes to the new
  address; without mail, the change is refused unless `SKIP_EMAIL_VERIFICATION` is on.
- Email verification is skipped only when `SKIP_EMAIL_VERIFICATION` is on (demo mode turns it on); debug mode no
  longer skips it.
- Seasonal checklist items can be read and changed only for your own property.
- Two sign-ups at the same moment can no longer both become the first account.
- The database password is no longer written to the logs.
- The backend server runs as an unprivileged user, not root. On start it hands the uploads volume to that user,
  so files written by older versions stay readable and writable.

### Fixed

- Uploaded documents are saved in the uploads volume, so they survive an upgrade, and nginx serves them. Existing
  document records are pointed at the new location on the first start.
- `/health` reaches the backend through nginx, and the backend container has a working health check.
- The Home Assistant properties endpoint returned a server error.
- With no sender address configured, email is skipped with a warning instead of failing.

### Changed

- Database changes now go through Alembic migrations. An existing database is recognised and kept; missing tables
  (such as contractors on older installs) are created. A database stamped by a newer version is refused with a
  message instead of being changed.
- Quick start is three commands, with `scripts/setup-env.sh` writing `.env` with generated secrets.
- Demo accounts use `@example.com` addresses.
- `MAIL_USE_SSL`, `CORS_ALLOWED_ORIGINS` and `TRUSTED_PROXY_COUNT` are passed through by every compose file.
- Python 3.15, Node 26, and current versions of Flask, SQLAlchemy, the JWT library and the frontend packages.
  Dependabot watches them.
- The API and Home Assistant guides use the address propertyPal is served at, and the Home Assistant example uses a
  REST sensor (Home Assistant has no REST to-do list).
- Unused scripts and settings (S3, an old entrypoint, empty modules) were removed.
- Screenshots retaken in light and dark.
