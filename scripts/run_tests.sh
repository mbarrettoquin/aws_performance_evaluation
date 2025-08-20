#!/bin/bash

# AWS Performance Evaluation Framework - Test Execution Script
# This script runs performance tests against all configured data stores

set -e

# Load environment variables
if [ -f "config/.env" ]; then
    source config/.env
else
    echo "Error: config/.env file not found."
    exit 1
fi

# Default values
DATASTORE="all"
DOCUMENTS=$TOTAL_DOCUMENTS
FIELDS=$FIELDS_PER_DOCUMENT

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --datastore)
            DATASTORE="$2"
            shift 2
            ;;
        --documents)
            DOCUMENTS="$2"
            shift 2
            ;;
        --fields)
            FIELDS="$2"
            shift 2
            ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --datastore STORE    Run tests for specific data store (documentdb|dynamodb|mongodb|couchbase|all)"
            echo "  --documents NUM      Number of documents to test with (default: $TOTAL_DOCUMENTS)"
            echo "  --fields NUM         Number of fields per document (default: $FIELDS_PER_DOCUMENT)"
            echo "  --help              Show this help message"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

echo "🧪 Starting Performance Tests"
echo "Data Store: $DATASTORE"
echo "Documents: $DOCUMENTS"
echo "Fields: $FIELDS"
echo ""

# Get ECS cluster information
CLUSTER_ARN=$(aws ecs describe-clusters \
    --clusters $ECS_CLUSTER_NAME \
    --query 'clusters[0].clusterArn' \
    --output text \
    --region $AWS_REGION)

if [ "$CLUSTER_ARN" == "None" ]; then
    echo "Error: ECS cluster not found. Run ./scripts/deploy.sh first."
    exit 1
fi

# Get task definition ARNs
PRODUCER_TASK_DEF=$(aws ecs describe-task-definition \
    --task-definition ${PROJECT_NAME}-data-producer \
    --query 'taskDefinition.taskDefinitionArn' \
    --output text \
    --region $AWS_REGION)

TESTER_TASK_DEF=$(aws ecs describe-task-definition \
    --task-definition ${PROJECT_NAME}-test-runner \
    --query 'taskDefinition.taskDefinitionArn' \
    --output text \
    --region $AWS_REGION)

# Create unique test run ID
TEST_RUN_ID=$(date +"%Y%m%d_%H%M%S")
echo "Test Run ID: $TEST_RUN_ID"

# Function to run ECS task
run_ecs_task() {
    local task_def=$1
    local environment=$2
    local task_name=$3
    
    echo "Starting $task_name..."
    
    task_arn=$(aws ecs run-task \
        --cluster $CLUSTER_ARN \
        --task-definition $task_def \
        --launch-type FARGATE \
        --network-configuration "awsvpcConfiguration={subnets=[$ECS_SUBNETS],securityGroups=[$ECS_SECURITY_GROUPS],assignPublicIp=DISABLED}" \
        --overrides "{\"containerOverrides\":[{\"name\":\"${task_name}\",\"environment\":[$environment]}]}" \
        --query 'tasks[0].taskArn' \
        --output text \
        --region $AWS_REGION)
    
    echo "Task ARN: $task_arn"
    
    # Wait for task to complete
    echo "Waiting for $task_name to complete..."
    aws ecs wait tasks-stopped \
        --cluster $CLUSTER_ARN \
        --tasks $task_arn \
        --region $AWS_REGION
    
    # Check exit code
    exit_code=$(aws ecs describe-tasks \
        --cluster $CLUSTER_ARN \
        --tasks $task_arn \
        --query 'tasks[0].containers[0].exitCode' \
        --output text \
        --region $AWS_REGION)
    
    if [ "$exit_code" != "0" ]; then
        echo "❌ $task_name failed with exit code: $exit_code"
        return 1
    else
        echo "✅ $task_name completed successfully"
        return 0
    fi
}

# Step 1: Generate and produce data to MSK
echo ""
echo "📊 Step 1: Generating and producing test data..."

producer_env=$(cat << EOF
{\"name\":\"TEST_RUN_ID\",\"value\":\"$TEST_RUN_ID\"},
{\"name\":\"TOTAL_DOCUMENTS\",\"value\":\"$DOCUMENTS\"},
{\"name\":\"FIELDS_PER_DOCUMENT\",\"value\":\"$FIELDS\"},
{\"name\":\"MSK_TOPIC_NAME\",\"value\":\"$MSK_TOPIC_NAME\"},
{\"name\":\"PRODUCER_BATCH_SIZE\",\"value\":\"$PRODUCER_BATCH_SIZE\"},
{\"name\":\"PRODUCER_RATE_LIMIT\",\"value\":\"$PRODUCER_RATE_LIMIT\"}
EOF
)

if ! run_ecs_task "$PRODUCER_TASK_DEF" "$producer_env" "data-producer"; then
    echo "❌ Data production failed. Exiting."
    exit 1
fi

# Step 2: Run performance tests
echo ""
echo "🏃 Step 2: Running performance tests..."

# Define data stores to test
case $DATASTORE in
    "documentdb")
        datastores=("documentdb")
        ;;
    "dynamodb")
        datastores=("dynamodb")
        ;;
    "mongodb")
        datastores=("mongodb")
        ;;
    "couchbase")
        datastores=("couchbase")
        ;;
    "all")
        datastores=("documentdb" "dynamodb" "mongodb" "couchbase")
        ;;
    *)
        echo "❌ Invalid datastore: $DATASTORE"
        echo "Valid options: documentdb, dynamodb, mongodb, couchbase, all"
        exit 1
        ;;
esac

# Run tests for each data store
for ds in "${datastores[@]}"; do
    echo ""
    echo "Testing $ds..."
    
    tester_env=$(cat << EOF
{\"name\":\"TEST_RUN_ID\",\"value\":\"$TEST_RUN_ID\"},
{\"name\":\"DATASTORE\",\"value\":\"$ds\"},
{\"name\":\"TOTAL_DOCUMENTS\",\"value\":\"$DOCUMENTS\"},
{\"name\":\"READ_SAMPLE_SIZE\",\"value\":\"$READ_SAMPLE_SIZE\"},
{\"name\":\"QUERY_SAMPLE_SIZE\",\"value\":\"$QUERY_SAMPLE_SIZE\"},
{\"name\":\"CONCURRENT_READERS\",\"value\":\"$CONCURRENT_READERS\"}
EOF
    )
    
    if ! run_ecs_task "$TESTER_TASK_DEF" "$tester_env" "test-runner"; then
        echo "⚠️  Tests for $ds failed, continuing with other data stores..."
    fi
done

# Step 3: Generate reports
echo ""
echo "📈 Step 3: Generating performance reports..."

report_env=$(cat << EOF
{\"name\":\"TEST_RUN_ID\",\"value\":\"$TEST_RUN_ID\"},
{\"name\":\"DATASTORES\",\"value\":\"$(IFS=,; echo "${datastores[*]}"))\"}
EOF
)

REPORTER_TASK_DEF=$(aws ecs describe-task-definition \
    --task-definition ${PROJECT_NAME}-results-aggregator \
    --query 'taskDefinition.taskDefinitionArn' \
    --output text \
    --region $AWS_REGION)

if ! run_ecs_task "$REPORTER_TASK_DEF" "$report_env" "results-aggregator"; then
    echo "⚠️  Report generation failed, but raw results are available in S3"
fi

echo ""
echo "🎉 Performance tests completed!"
echo ""
echo "📊 Results available at:"
echo "S3 Bucket: s3://${RESULTS_BUCKET_NAME}/"
echo "Test Run ID: $TEST_RUN_ID"
echo ""
echo "🔍 To view results:"
echo "aws s3 ls s3://${RESULTS_BUCKET_NAME}/reports/${TEST_RUN_ID}/ --recursive"
echo "aws s3 sync s3://${RESULTS_BUCKET_NAME}/reports/${TEST_RUN_ID}/ ./results/"
