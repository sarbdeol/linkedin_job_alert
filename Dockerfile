FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY *.py .
COPY config.json .

# Create data volume mount point
RUN mkdir -p /app/data

# Use data directory for persistent storage
ENV DB_PATH=/app/data/jobs.db
ENV LOG_PATH=/app/data/job_alerts.log

CMD ["python", "-u", "main.py"]
