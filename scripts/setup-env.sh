#!/usr/bin/env sh
# Create .env from .env.example with real, generated secrets.
#
# propertyPal refuses to start on empty or published placeholder secrets, because
# anyone could forge sign-in tokens with them. This writes long random values for
# SECRET_KEY, JWT_SECRET_KEY and POSTGRES_PASSWORD so there is nothing to edit.
#
# POSIX sh and no dependencies: it runs before Docker, on whatever the host has.
#
# It will not overwrite an existing .env: new secrets would sign everyone out, and
# a new POSTGRES_PASSWORD would not match the one already in the database volume.

set -eu

cd "$(dirname "$0")/.."

if [ -f .env ]; then
    echo ".env already exists, leaving it alone."
    echo "Delete it first only if you really want new secrets (this signs everyone out, and the"
    echo "database password must still match the one your database volume was created with)."
    exit 0
fi

if [ ! -f .env.example ]; then
    echo "error: .env.example not found. Run this from a propertyPal Core checkout." >&2
    exit 1
fi

# openssl is on nearly every host; fall back to /dev/urandom if not.
gen_secret() {
    if command -v openssl > /dev/null 2>&1; then
        openssl rand -hex 32
    else
        LC_ALL=C tr -dc 'a-f0-9' < /dev/urandom | head -c 64
        echo
    fi
}

SECRET_KEY_VALUE=$(gen_secret)
JWT_SECRET_KEY_VALUE=$(gen_secret)
DB_PASSWORD_VALUE=$(gen_secret | cut -c1-32)

# awk rather than sed -i, which takes different arguments on macOS and Linux.
umask 077
awk -v secret="$SECRET_KEY_VALUE" -v jwt="$JWT_SECRET_KEY_VALUE" -v dbpw="$DB_PASSWORD_VALUE" '
    /^SECRET_KEY=/        { print "SECRET_KEY=" secret; next }
    /^JWT_SECRET_KEY=/    { print "JWT_SECRET_KEY=" jwt; next }
    /^POSTGRES_PASSWORD=/ { print "POSTGRES_PASSWORD=" dbpw; next }
    { print }
' .env.example > .env
chmod 600 .env

echo "Wrote .env with generated SECRET_KEY, JWT_SECRET_KEY and POSTGRES_PASSWORD (mode 600)."
echo
echo "Next:"
echo "  docker compose up -d"
echo "  open http://localhost      # the first account to sign up becomes the owner"
