#!/bin/bash
set -e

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

# Check if we need to initialize the database
DB_TABLES=$(PGPASSWORD=$DB_PASSWORD psql -h $DB_HOST -p $DB_PORT -U $DB_USER -d $DB_NAME -t -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='public'" | tr -d ' ')

echo "Found $DB_TABLES tables in database"

# For fresh databases, create tables directly from models
if [ $DB_TABLES -lt 5 ]; then
    echo "Database appears to be empty. Creating tables from models..."
    python -c "
from app import create_app, db
app = create_app()
with app.app_context():
    db.create_all()
    print('Tables created successfully!')
"
    echo "Database initialized!"
else
    echo "Database already has tables, checking migrations..."
    # Only run migrations if migrations folder exists and has versions
    if [ -d "migrations/versions" ] && [ "$(ls -A migrations/versions 2>/dev/null)" ]; then
        echo "Applying any pending migrations..."
        flask db upgrade || echo "Migration failed, but continuing..."
    fi
fi

# Older versions saved documents inside the container, outside the uploads
# volume. Move any that are still there into the volume (safe to repeat).
python -c "
from run import app
from app.legacy_uploads import move_legacy_uploads
with app.app_context():
    move_legacy_uploads(app)
" || echo "Warning: could not move documents from the old upload folder"

# Start application based on environment
if [ "$FLASK_ENV" = "production" ]; then
    echo "Starting production server with gunicorn..."
    exec gunicorn --bind 0.0.0.0:5008 --workers 2 --timeout 120 "run:app"
else
    echo "Starting development server..."
    exec python run.py
fi