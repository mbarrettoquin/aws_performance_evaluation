#!/bin/bash

# AWS Performance Evaluation Framework - Deployment Script
# This script deploys the complete infrastructure needed for performance testing

set -e  # Exit on any error

# Load environment variables
if [ -f "config/.env" ]; then
    source config/.env
else
    echo "Error: config/.env file not found. Please copy config/env.template to config/.env and configure."
    exit 1
fi

# Verify required variables
if [ -z "$AWS_REGION" ] || [ -z "$PROJECT_NAME" ] || [ -z "$DOCUMENTDB_PASSWORD" ]; then
    echo "Error: Required environment variables not set. Check config/.env"
    exit 1
fi

echo "🚀 Starting deployment of AWS Performance Evaluation Framework..."
echo "Project: $PROJECT_NAME"
echo "Region: $AWS_REGION"

# Get AWS Account ID
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
export AWS_ACCOUNT_ID

echo "Account: $AWS_ACCOUNT_ID"

# Deploy infrastructure in correct order
echo ""
echo "📡 Deploying networking infrastructure..."
aws cloudformation deploy \
    --template-file infrastructure/cloudformation/networking.yaml \
    --stack-name ${PROJECT_NAME}-networking \
    --parameter-overrides ProjectName=$PROJECT_NAME \
    --region $AWS_REGION

echo ""
echo "📊 Deploying MSK cluster..."
aws cloudformation deploy \
    --template-file infrastructure/cloudformation/msk-cluster.yaml \
    --stack-name ${PROJECT_NAME}-msk \
    --parameter-overrides ProjectName=$PROJECT_NAME \
    --region $AWS_REGION

echo ""
echo "🗄️  Deploying DocumentDB cluster..."
aws cloudformation deploy \
    --template-file infrastructure/cloudformation/documentdb.yaml \
    --stack-name ${PROJECT_NAME}-documentdb \
    --parameter-overrides \
        ProjectName=$PROJECT_NAME \
        MasterUsername=$DOCUMENTDB_USERNAME \
        MasterUserPassword=$DOCUMENTDB_PASSWORD \
    --region $AWS_REGION

echo ""
echo "⚡ Deploying DynamoDB table..."
aws cloudformation deploy \
    --template-file infrastructure/cloudformation/dynamodb.yaml \
    --stack-name ${PROJECT_NAME}-dynamodb \
    --parameter-overrides ProjectName=$PROJECT_NAME \
    --region $AWS_REGION

echo ""
echo "🐳 Deploying ECS cluster..."
aws cloudformation deploy \
    --template-file infrastructure/cloudformation/ecs-cluster.yaml \
    --stack-name ${PROJECT_NAME}-ecs \
    --parameter-overrides ProjectName=$PROJECT_NAME \
    --capabilities CAPABILITY_IAM \
    --region $AWS_REGION

# Build and push Docker images
echo ""
echo "🐳 Building and pushing Docker images..."

# Get ECR repository URIs from CloudFormation outputs
ECR_REPO_PRODUCER=$(aws cloudformation describe-stacks \
    --stack-name ${PROJECT_NAME}-ecs \
    --query 'Stacks[0].Outputs[?OutputKey==`DataProducerECRRepository`].OutputValue' \
    --output text \
    --region $AWS_REGION)

ECR_REPO_TESTER=$(aws cloudformation describe-stacks \
    --stack-name ${PROJECT_NAME}-ecs \
    --query 'Stacks[0].Outputs[?OutputKey==`TestRunnerECRRepository`].OutputValue' \
    --output text \
    --region $AWS_REGION)

# Login to ECR
aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ECR_REPO_PRODUCER

# Build and push data producer image
echo "Building data producer image..."
docker build -t ${PROJECT_NAME}-data-producer ./docker/data-producer/
docker tag ${PROJECT_NAME}-data-producer:latest $ECR_REPO_PRODUCER:latest
docker push $ECR_REPO_PRODUCER:latest

# Build and push test runner image
echo "Building test runner image..."
docker build -t ${PROJECT_NAME}-test-runner ./docker/test-runner/
docker tag ${PROJECT_NAME}-test-runner:latest $ECR_REPO_TESTER:latest
docker push $ECR_REPO_TESTER:latest

# Update environment file with deployment outputs
echo ""
echo "📝 Updating environment configuration..."

# Get VPC information for third-party setup
VPC_ID=$(aws cloudformation describe-stacks \
    --stack-name ${PROJECT_NAME}-networking \
    --query 'Stacks[0].Outputs[?OutputKey==`VPCId`].OutputValue' \
    --output text \
    --region $AWS_REGION)

PRIVATE_SUBNETS=$(aws cloudformation describe-stacks \
    --stack-name ${PROJECT_NAME}-networking \
    --query 'Stacks[0].Outputs[?OutputKey==`PrivateSubnets`].OutputValue' \
    --output text \
    --region $AWS_REGION)

ECS_SECURITY_GROUP=$(aws cloudformation describe-stacks \
    --stack-name ${PROJECT_NAME}-ecs \
    --query 'Stacks[0].Outputs[?OutputKey==`ECSSecurityGroup`].OutputValue' \
    --output text \
    --region $AWS_REGION)

# Update .env file
sed -i "s/AWS_ACCOUNT_ID=.*/AWS_ACCOUNT_ID=$AWS_ACCOUNT_ID/" config/.env
sed -i "s/ECS_SUBNETS=.*/ECS_SUBNETS=$PRIVATE_SUBNETS/" config/.env
sed -i "s/ECS_SECURITY_GROUPS=.*/ECS_SECURITY_GROUPS=$ECS_SECURITY_GROUP/" config/.env
sed -i "s/RESULTS_BUCKET_NAME=.*/RESULTS_BUCKET_NAME=${PROJECT_NAME}-results-${AWS_ACCOUNT_ID}/" config/.env

echo ""
echo "✅ Deployment completed successfully!"
echo ""
echo "📋 Next steps:"
echo "1. Configure third-party data stores (MongoDB Atlas, Couchbase Capella)"
echo "2. Update connection strings in config/.env"
echo "3. Run performance tests: ./scripts/run_tests.sh"
echo ""
echo "🔗 Useful information:"
echo "VPC ID: $VPC_ID"
echo "Private Subnets: $PRIVATE_SUBNETS"
echo "ECS Security Group: $ECS_SECURITY_GROUP"
echo ""
echo "💡 Use these details to configure network access for third-party services."
