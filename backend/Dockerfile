FROM python:3.15-slim-bookworm

WORKDIR /app

# Set environment variables for Python behavior
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install system dependencies
# postgresql-client: entrypoint.sh waits for the database with psql
# curl: the HEALTHCHECK below
RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy the entrypoint script (this will be overridden by the actual file copy later)
COPY entrypoint.sh /app/
RUN chmod +x /app/entrypoint.sh

# The app user's home, also when the container is started with --user 10001:
# gunicorn keeps a control socket under $HOME, and root's home is not writable.
ENV HOME=/home/propertypal

# The server runs as this user, not root. entrypoint.sh starts as root only to
# hand the uploads volume to it (older versions wrote it as root), then drops to it.
RUN groupadd --system --gid 10001 propertypal && \
    useradd --system --uid 10001 --gid propertypal --create-home --home-dir /home/propertypal propertypal && \
    mkdir -p /app/uploads/documents/photos && \
    chown -R propertypal:propertypal /app/uploads && \
    chmod -R 755 /app/uploads



# Copy the application code
COPY . .

# Create a volume for persistent data
VOLUME ["/app/uploads"]

# Expose the application port
EXPOSE 5008

# Set healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=45s --retries=3 \
  CMD curl -fsS http://localhost:5008/health || exit 1

# Use entrypoint script to handle initialization
ENTRYPOINT ["/app/entrypoint.sh"]