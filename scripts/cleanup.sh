#!/bin/bash

# AWS Performance Evaluation Framework - Cleanup Script
# This script removes all AWS resources created by the framework

set -e

# Load environment variables
if [ -f "config/.env" ]; then
    source config/.env
else
    echo "Error: config/.env file not found."
    exit 1
fi

echo "🧹 Starting cleanup of AWS Performance Evaluation Framework..."
echo "Project: $PROJECT_NAME"
echo "Region: $AWS_REGION"
echo ""

# Confirmation prompt
read -p "⚠️  This will DELETE ALL AWS resources for this project. Are you sure? (yes/no): " confirm
if [ "$confirm" != "yes" ]; then
    echo "Cleanup cancelled."
    exit 0
fi

echo ""
echo "🗑️  Removing AWS resources..."

# Function to safely delete CloudFormation stack
delete_stack() {
    local stack_name=$1
    local description=$2
    
    echo "Deleting $description..."
    
    if aws cloudformation describe-stacks --stack-name $stack_name --region $AWS_REGION >/dev/null 2>&1; then
        aws cloudformation delete-stack --stack-name $stack_name --region $AWS_REGION
        echo "Waiting for $stack_name deletion to complete..."
        aws cloudformation wait stack-delete-complete --stack-name $stack_name --region $AWS_REGION || true
        echo "✅ $description deleted"
    else
        echo "ℹ️  $description doesn't exist or already deleted"
    fi
}

# Function to empty and delete S3 bucket
cleanup_s3_bucket() {
    local bucket_name=$1
    
    echo "Cleaning up S3 bucket: $bucket_name..."
    
    if aws s3api head-bucket --bucket $bucket_name --region $AWS_REGION >/dev/null 2>&1; then
        # Empty bucket first
        echo "Emptying S3 bucket..."
        aws s3 rm s3://$bucket_name --recursive --region $AWS_REGION || true
        
        # Delete bucket
        echo "Deleting S3 bucket..."
        aws s3api delete-bucket --bucket $bucket_name --region $AWS_REGION || true
        echo "✅ S3 bucket deleted"
    else
        echo "ℹ️  S3 bucket doesn't exist or already deleted"
    fi
}

# Function to delete ECR repositories
cleanup_ecr_repositories() {
    echo "Cleaning up ECR repositories..."
    
    # List of repository names
    repositories=(
        "${PROJECT_NAME}-data-producer"
        "${PROJECT_NAME}-test-runner"
        "${PROJECT_NAME}-results-aggregator"
    )
    
    for repo in "${repositories[@]}"; do
        if aws ecr describe-repositories --repository-names $repo --region $AWS_REGION >/dev/null 2>&1; then
            echo "Deleting ECR repository: $repo"
            aws ecr delete-repository --repository-name $repo --force --region $AWS_REGION || true
        fi
    done
    echo "✅ ECR repositories cleaned up"
}

# Stop any running ECS tasks
echo "Stopping running ECS tasks..."
CLUSTER_ARN=$(aws ecs describe-clusters \
    --clusters $ECS_CLUSTER_NAME \
    --query 'clusters[0].clusterArn' \
    --output text \
    --region $AWS_REGION 2>/dev/null || echo "None")

if [ "$CLUSTER_ARN" != "None" ]; then
    # List and stop running tasks
    running_tasks=$(aws ecs list-tasks \
        --cluster $CLUSTER_ARN \
        --query 'taskArns' \
        --output text \
        --region $AWS_REGION 2>/dev/null || echo "")
    
    if [ -n "$running_tasks" ] && [ "$running_tasks" != "None" ]; then
        echo "Stopping running tasks..."
        for task in $running_tasks; do
            aws ecs stop-task --cluster $CLUSTER_ARN --task $task --region $AWS_REGION || true
        done
    fi
fi

# Clean up S3 bucket (must be done before deleting ECS stack)
if [ -n "$AWS_ACCOUNT_ID" ]; then
    cleanup_s3_bucket "${PROJECT_NAME}-results-${AWS_ACCOUNT_ID}"
fi

# Clean up ECR repositories (must be done before deleting ECS stack)
cleanup_ecr_repositories

# Delete stacks in reverse dependency order
delete_stack "${PROJECT_NAME}-ecs" "ECS cluster and task definitions"
delete_stack "${PROJECT_NAME}-dynamodb" "DynamoDB table"
delete_stack "${PROJECT_NAME}-documentdb" "DocumentDB cluster"
delete_stack "${PROJECT_NAME}-msk" "MSK cluster"
delete_stack "${PROJECT_NAME}-networking" "VPC and networking"

echo ""
echo "✅ AWS cleanup completed!"
echo ""
echo "⚠️  Manual cleanup required for:"
echo "1. MongoDB Atlas cluster (delete from cloud.mongodb.com)"
echo "2. Couchbase Capella cluster (delete from cloud.couchbase.com)"
echo ""
echo "💡 These third-party resources were not deleted automatically"
echo "   to prevent accidental data loss. Please delete them manually"
echo "   from their respective consoles."
echo ""
echo "🧹 Local cleanup:"
echo "   You may also want to remove:"
echo "   - Docker images: docker rmi \$(docker images | grep $PROJECT_NAME | awk '{print \$3}')"
echo "   - This project directory (if no longer needed)"
