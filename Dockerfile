# Mobile Factory Agent Sandbox
FROM ubuntu:22.04

# Prevent interactive prompts during build
ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=UTC

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    git \
    unzip \
    wget \
    python3 \
    python3-venv \
    python3-pip \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install Flutter SDK
ENV FLUTTER_VERSION="3.22.2"
ENV FLUTTER_HOME="/opt/flutter"
RUN mkdir -p ${FLUTTER_HOME} \
    && cd /opt \
    && wget -q https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_${FLUTTER_VERSION}-stable.tar.xz \
    && tar xf flutter_linux_${FLUTTER_VERSION}-stable.tar.xz \
    && rm flutter_linux_${FLUTTER_VERSION}-stable.tar.xz

ENV PATH="${FLUTTER_HOME}/bin:${PATH}"

# Pre-cache Flutter artifacts for faster agent runs
RUN git config --global --add safe.directory /opt/flutter
RUN flutter precache --no-ios

# Create working directory
WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt

# Copy the factory source code
COPY . .

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV ANTHROPIC_API_KEY=""

# Default command: show help
CMD ["python3", "cli/run.py", "--help"]
