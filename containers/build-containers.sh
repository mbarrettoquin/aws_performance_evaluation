#!/bin/bash

# Build and push Docker images to ECR
# This script builds all containers and pushes them to Amazon ECR

set -e

# Configuration
PROJECT_NAME="${PROJECT_NAME:-aws-performance-evaluation}"
AWS_REGION="${AWS_REGION:-us-east-1}"
AWS_ACCOUNT_ID="${AWS_ACCOUNT_ID}"

if [ -z "$AWS_ACCOUNT_ID" ]; then
    echo "Error: AWS_ACCOUNT_ID environment variable is required"
    exit 1
fi

ECR_REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Building and pushing Docker images for ${PROJECT_NAME}${NC}"

# Login to ECR
echo -e "${YELLOW}Logging in to ECR...${NC}"
aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ECR_REGISTRY

# Build and push data producer
echo -e "${YELLOW}Building data producer container...${NC}"
docker build -f containers/Dockerfile.producer -t ${PROJECT_NAME}-data-producer .

echo -e "${YELLOW}Tagging and pushing data producer...${NC}"
docker tag ${PROJECT_NAME}-data-producer:latest ${ECR_REGISTRY}/${PROJECT_NAME}-data-producer:latest
docker push ${ECR_REGISTRY}/${PROJECT_NAME}-data-producer:latest

# Build and push performance tester
echo -e "${YELLOW}Building performance tester container...${NC}"
docker build -f containers/Dockerfile.tester -t ${PROJECT_NAME}-performance-tester .

echo -e "${YELLOW}Tagging and pushing performance tester...${NC}"
docker tag ${PROJECT_NAME}-performance-tester:latest ${ECR_REGISTRY}/${PROJECT_NAME}-performance-tester:latest
docker push ${ECR_REGISTRY}/${PROJECT_NAME}-performance-tester:latest

# Build and push results aggregator
echo -e "${YELLOW}Building results aggregator container...${NC}"
docker build -f containers/Dockerfile.aggregator -t ${PROJECT_NAME}-results-aggregator .

echo -e "${YELLOW}Tagging and pushing results aggregator...${NC}"
docker tag ${PROJECT_NAME}-results-aggregator:latest ${ECR_REGISTRY}/${PROJECT_NAME}-results-aggregator:latest
docker push ${ECR_REGISTRY}/${PROJECT_NAME}-results-aggregator:latest

echo -e "${GREEN}All containers built and pushed successfully!${NC}"
echo -e "${GREEN}Images available at:${NC}"
echo -e "  ${ECR_REGISTRY}/${PROJECT_NAME}-data-producer:latest"
echo -e "  ${ECR_REGISTRY}/${PROJECT_NAME}-performance-tester:latest"
echo -e "  ${ECR_REGISTRY}/${PROJECT_NAME}-results-aggregator:latest"
