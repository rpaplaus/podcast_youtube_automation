FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Copy application code
COPY . .

# Install the package with dev dependencies
RUN pip install --no-cache-dir -e ".[dev]"

# Create directories
RUN mkdir -p input outputs configs

# Default command: show help
ENTRYPOINT ["python", "-m", "app.main"]
CMD ["--help"]
