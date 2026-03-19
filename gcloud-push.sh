#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

# Define variables
PROJECT_ID="myassistant-440206"
REGION="asia-southeast1"
REPO="docker-repo"
IMAGE_NAME="memory-api"
TAG="v2.1.0"
IMAGE_PATH="$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/$IMAGE_NAME:$TAG"

echo "🚀 Deploying $IMAGE_NAME to Google Registry..."

# Check if gcloud is authenticated
if ! gcloud auth print-identity-token > /dev/null 2>&1; then
    echo "🔑 You need to log in to Google Cloud..."
    gcloud auth login
fi

# Authenticate Docker with Google Artifact Registry
gcloud auth configure-docker "$REGION-docker.pkg.dev"

# Build the Docker image
echo "🔨 Building Docker image..."
docker build -t "$IMAGE_PATH" .

# Push the Docker image to Google Artifact Registry
echo "🚀 Pushing Docker image to Artifact Registry..."
docker push "$IMAGE_PATH"
