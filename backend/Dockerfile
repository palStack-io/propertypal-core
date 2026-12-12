FROM python:3.9-bookworm

WORKDIR /app

# Set environment variables for Python behavior
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client \
    libpq-dev \
    gcc \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install gunicorn

# Copy the entrypoint script (this will be overridden by the actual file copy later)
COPY entrypoint.sh /app/
RUN chmod +x /app/entrypoint.sh

# Create upload directories with proper permissions
RUN mkdir -p /app/uploads/documents/photos && \
    chmod -R 755 /app/uploads


COPY reset_app.py /app/reset_app.py
RUN chmod +x /app/reset_app.py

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