#!/bin/bash
set -e

APP_USER=propertypal
UPLOADS=${UPLOAD_FOLDER:-/app/uploads}
# Where versions before the upload-folder fix saved documents (app/legacy_uploads.py)
LEGACY_UPLOADS=/app/app/uploads

# Started as root: make the uploads volume the app user's (own_uploads.sh, which
# never follows a symbolic link), then run this script again as that user.
# HOME comes from the Dockerfile, so it is the app user's home either way.
if [ "$(id -u)" = "0" ]; then
    if id "$APP_USER" > /dev/null 2>&1; then
        bash "$(dirname "$0")/own_uploads.sh" "$UPLOADS" "$APP_USER" "$APP_USER"
        # The app user moves old documents out of the legacy folder at start-up
        # (below), so it must own them first. Only there when a developer mounts
        # the source over /app; a link there is left alone.
        if [ -L "$LEGACY_UPLOADS" ]; then
            echo "Warning: $LEGACY_UPLOADS is a symbolic link; documents in it are not moved."
        elif [ -d "$LEGACY_UPLOADS" ]; then
            bash "$(dirname "$0")/own_uploads.sh" "$LEGACY_UPLOADS" "$APP_USER" "$APP_USER"
        fi
        exec setpriv --reuid="$APP_USER" --regid="$APP_USER" --init-groups "$0" "$@"
    fi
fi

# Database credentials from environment
DB_USER=${POSTGRES_USER:-propertypal}
DB_PASSWORD=${POSTGRES_PASSWORD:-propertypal}
DB_NAME=${POSTGRES_DB:-propertypal}
DB_HOST=${DATABASE_HOST:-db}
DB_PORT=${DATABASE_PORT:-5432}

# Construct DATABASE_URL if not provided
if [ -z "$DATABASE_URL" ]; then
    export DATABASE_URL="postgresql://${DB_USER}:${DB_PASSWORD}@${DB_HOST}:${DB_PORT}/${DB_NAME}"
fi

# Log where the database is, never the user name or password in the URL
echo "Using database: $(echo "$DATABASE_URL" | sed -E 's#//[^/]*@#//#')"
export SQLALCHEMY_DATABASE_URI=$DATABASE_URL

# Wait for PostgreSQL to be ready with better error handling
echo "Waiting for PostgreSQL to start..."
export PGPASSWORD=$DB_PASSWORD

max_tries=30
count=0
until PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -p $DB_PORT -U $DB_USER -d $DB_NAME -c "SELECT 1" > /dev/null 2>&1; do
    echo "Waiting for database connection... (attempt $((count+1))/$max_tries)"
    sleep 3
    count=$((count+1))
    if [ $count -ge $max_tries ]; then
        echo "Error: Could not connect to database after $max_tries attempts"
        exit 1
    fi
done
echo "Database is ready!"

# One start-up step, in this order, in a single process:
# 1. create or update the schema (every migration checks what exists first, so
#    this works on an empty database and on one made by any earlier version);
# 2. move documents older versions saved inside the container into the volume;
# 3. seed the demo accounts when DEMO_MODE=true and the database has no users.
# A failed migration stops the start-up. The server below does not seed again.
export FLASK_APP=run.py
export PROPERTYPAL_AUTO_SEED=0
echo "Updating the database schema..."
python -c "
from run import app
from app import auto_seed_demo
from app.db_setup import upgrade_database
from app.legacy_uploads import move_legacy_uploads
upgrade_database(app)
print('Database schema is up to date.')
with app.app_context():
    try:
        move_legacy_uploads(app)
    except Exception as exc:
        # Safe to retry: the next start picks up where this one stopped.
        print(f'Warning: could not move documents from the old upload folder: {exc}')
    auto_seed_demo()
"

# Start application based on environment
if [ "$FLASK_ENV" = "production" ]; then
    echo "Starting production server with gunicorn..."
    exec gunicorn --bind 0.0.0.0:5008 --workers 2 --timeout 120 "run:app"
else
    echo "Starting development server..."
    exec python run.py
fi