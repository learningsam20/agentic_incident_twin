#!/usr/bin/env bash
# ==============================================================================
# IncidentTwin: 1-Click AWS Deployment Script
# Supports: AWS App Runner (Recommended / Instant HTTPS) & AWS ECS Fargate
# ==============================================================================

set -euo pipefail

APP_NAME="incidenttwin"
AWS_REGION="${AWS_DEFAULT_REGION:-${AWS_REGION:-ap-south-1}}"
ENV_FILE=".env"

# Colors for terminal output
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}======================================================================${NC}"
echo -e "${BLUE}        🪳 IncidentTwin 1-Click AWS Deployment Script                 ${NC}"
echo -e "${BLUE}======================================================================${NC}"

# Check prerequisites
if ! command -v aws &> /dev/null; then
    echo -e "${RED}[ERROR] AWS CLI is not installed. Please install it first.${NC}"
    exit 1
fi

if ! command -v docker &> /dev/null; then
    echo -e "${RED}[ERROR] Docker is not installed or running. Please start Docker.${NC}"
    exit 1
fi

if [ ! -f "$ENV_FILE" ]; then
    echo -e "${RED}[ERROR] .env file not found. Copy .env.example and configure CockroachDB & AWS keys.${NC}"
    exit 1
fi

# Load variables from .env
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

# AWS Account ID
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query "Account" --output text 2>/dev/null || true)
if [ -z "$AWS_ACCOUNT_ID" ]; then
    echo -e "${RED}[ERROR] AWS CLI is not authenticated. Please run 'aws configure' or export AWS credentials.${NC}"
    exit 1
fi

echo -e "AWS Account ID: ${GREEN}${AWS_ACCOUNT_ID}${NC}"
echo -e "AWS Region:     ${GREEN}${AWS_REGION}${NC}"
echo -e "Cockroach Host: ${GREEN}${COCKROACH_HOST:-localhost}${NC}"
echo ""

ECR_REPO_NAME="incidenttwin-app"
ECR_URI="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPO_NAME}"
IMAGE_TAG="$(date +%Y%m%d%H%M%S)"

# ------------------------------------------------------------------------------
# 1. Build and Push Container Image to Amazon ECR
# ------------------------------------------------------------------------------
echo -e "${BLUE}==> [1/3] Ensuring Amazon ECR repository exists...${NC}"
aws ecr create-repository --repository-name "$ECR_REPO_NAME" --region "$AWS_REGION" >/dev/null 2>&1 || true
echo -e "${GREEN}✓ ECR Repository ready: ${ECR_URI}${NC}"

echo -e "${BLUE}==> [2/3] Building production Docker container image (linux/amd64)...${NC}"
docker build --platform linux/amd64 -t "${ECR_REPO_NAME}:latest" -t "${ECR_URI}:latest" -t "${ECR_URI}:${IMAGE_TAG}" .

echo -e "${BLUE}==> Authenticating Docker to Amazon ECR...${NC}"
if ! aws ecr get-login-password --region "$AWS_REGION" 2>/dev/null | docker login --username AWS --password-stdin "${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"; then
    echo ""
    echo -e "${RED}======================================================================${NC}"
    echo -e "${RED}[ERROR] AWS IAM Permission Denied for Amazon ECR Authentication!     ${NC}"
    echo -e "${RED}======================================================================${NC}"
    exit 1
fi

echo -e "${BLUE}==> Pushing image to Amazon ECR...${NC}"
docker push "${ECR_URI}:latest"
docker push "${ECR_URI}:${IMAGE_TAG}"
echo -e "${GREEN}✓ Image pushed to ECR: ${ECR_URI}:latest${NC}"

# ------------------------------------------------------------------------------
# 2. Deploy to AWS App Runner (Default & Simplest 1-Click Target)
# ------------------------------------------------------------------------------
echo ""
echo -e "${BLUE}==> [3/3] Deploying to AWS App Runner...${NC}"

# Use the App Runner ECR Access Role
ROLE_NAME="${APP_RUNNER_ROLE:-AppRunnerECRAccessRole}"
ROLE_ARN="arn:aws:iam::${AWS_ACCOUNT_ID}:role/${ROLE_NAME}"


SERVICE_ARN=$(aws apprunner list-services --region "$AWS_REGION" --query "ServiceSummaryList[?ServiceName=='${APP_NAME}'].ServiceArn" --output text 2>/dev/null || true)

PAYLOAD_FILE="/tmp/apprunner_config_$$.json"
cat <<EOF > "$PAYLOAD_FILE"
{
  "ImageRepository": {
    "ImageIdentifier": "${ECR_URI}:latest",
    "ImageConfiguration": {
      "Port": "8080",
      "RuntimeEnvironmentVariables": {
        "COCKROACH_HOST": "${COCKROACH_HOST}",
        "COCKROACH_PORT": "${COCKROACH_PORT}",
        "COCKROACH_USER": "${COCKROACH_USER}",
        "COCKROACH_PASSWORD": "${COCKROACH_PASSWORD}",
        "COCKROACH_DB": "${COCKROACH_DB}",
        "COCKROACH_SSLMODE": "${COCKROACH_SSLMODE}",
        "AWS_REGION": "${AWS_REGION}",
        "BEDROCK_MODEL_ID": "${BEDROCK_MODEL_ID:-anthropic.claude-3-5-sonnet-20240620-v1}",
        "AWS_ACCESS_KEY_ID": "${AWS_ACCESS_KEY_ID:-}",
        "AWS_SECRET_ACCESS_KEY": "${AWS_SECRET_ACCESS_KEY:-}",
        "SIMULATE_AWS": "${SIMULATE_AWS:-false}"
      }
    },
    "ImageRepositoryType": "ECR"
  },
  "AuthenticationConfiguration": {
    "AccessRoleArn": "${ROLE_ARN}"
  },
  "AutoDeploymentsEnabled": false
}
EOF

if [ -n "$SERVICE_ARN" ]; then
    echo -e "${YELLOW}Existing App Runner service found (${SERVICE_ARN}). Updating service configuration...${NC}"
    aws apprunner update-service \
        --service-arn "$SERVICE_ARN" \
        --region "$AWS_REGION" \
        --source-configuration "file://${PAYLOAD_FILE}" > /dev/null
    
    SERVICE_URL=$(aws apprunner describe-service --service-arn "$SERVICE_ARN" --region "$AWS_REGION" --query "Service.ServiceUrl" --output text)
    echo -e "${GREEN}✓ Update triggered!${NC}"
else
    echo -e "${BLUE}Creating new AWS App Runner service '${APP_NAME}'...${NC}"
    SERVICE_URL=$(aws apprunner create-service \
        --service-name "$APP_NAME" \
        --region "$AWS_REGION" \
        --source-configuration "file://${PAYLOAD_FILE}" \
        --instance-configuration "{\"Cpu\": \"1 vCPU\", \"Memory\": \"2 GB\"}" \
        --query "Service.ServiceUrl" --output text)
fi
rm -f "$PAYLOAD_FILE"

echo -e "${GREEN}======================================================================${NC}"
echo -e "${GREEN}  🎉 Deployment Initiated on AWS App Runner!                          ${NC}"
echo -e "${GREEN}  Public HTTPS Endpoint: https://${SERVICE_URL}                       ${NC}"
echo -e "${GREEN}======================================================================${NC}"
echo ""
echo -e "You can monitor the service live in the AWS App Runner console or via:"
echo -e "  aws apprunner describe-service --service-arn ${SERVICE_ARN:-...} --query Service.Status"

