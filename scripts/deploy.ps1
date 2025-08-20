# AWS Performance Evaluation Framework - PowerShell Deployment Script
# This script deploys the complete infrastructure needed for performance testing

param(
    [string]$ConfigFile = "config\.env"
)

# Function to load environment variables from .env file
function Load-EnvFile {
    param([string]$FilePath)
    
    if (-not (Test-Path $FilePath)) {
        Write-Error "Error: $FilePath file not found. Please copy config\env.template to config\.env and configure."
        exit 1
    }
    
    Get-Content $FilePath | ForEach-Object {
        if ($_ -match '^([^#][^=]+)=(.*)$') {
            $name = $matches[1].Trim()
            $value = $matches[2].Trim()
            [Environment]::SetEnvironmentVariable($name, $value, "Process")
        }
    }
}

Write-Host "🚀 Starting deployment of AWS Performance Evaluation Framework..." -ForegroundColor Green

# Load environment variables
Load-EnvFile -FilePath $ConfigFile

# Verify required variables
$PROJECT_NAME = $env:PROJECT_NAME
$AWS_REGION = $env:AWS_REGION
$DOCUMENTDB_PASSWORD = $env:DOCUMENTDB_PASSWORD

if (-not $PROJECT_NAME -or -not $AWS_REGION -or -not $DOCUMENTDB_PASSWORD) {
    Write-Error "Error: Required environment variables not set. Check config\.env"
    exit 1
}

Write-Host "Project: $PROJECT_NAME" -ForegroundColor Cyan
Write-Host "Region: $AWS_REGION" -ForegroundColor Cyan

# Get AWS Account ID
try {
    $AWS_ACCOUNT_ID = (aws sts get-caller-identity --query Account --output text)
    if ($LASTEXITCODE -ne 0) { throw "Failed to get AWS account ID" }
    $env:AWS_ACCOUNT_ID = $AWS_ACCOUNT_ID
    Write-Host "Account: $AWS_ACCOUNT_ID" -ForegroundColor Cyan
} catch {
    Write-Error "Error: Failed to get AWS account ID. Ensure AWS CLI is configured."
    exit 1
}

# Deploy infrastructure in correct order
Write-Host ""
Write-Host "📡 Deploying networking infrastructure..." -ForegroundColor Yellow
aws cloudformation deploy `
    --template-file infrastructure\cloudformation\networking.yaml `
    --stack-name "$PROJECT_NAME-networking" `
    --parameter-overrides ProjectName=$PROJECT_NAME `
    --region $AWS_REGION

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to deploy networking infrastructure"
    exit 1
}

Write-Host ""
Write-Host "📊 Deploying MSK cluster..." -ForegroundColor Yellow
aws cloudformation deploy `
    --template-file infrastructure\cloudformation\msk-cluster.yaml `
    --stack-name "$PROJECT_NAME-msk" `
    --parameter-overrides ProjectName=$PROJECT_NAME `
    --capabilities CAPABILITY_NAMED_IAM `
    --region $AWS_REGION

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to deploy MSK cluster"
    exit 1
}

Write-Host ""
Write-Host "🗄️ Deploying DocumentDB cluster..." -ForegroundColor Yellow
aws cloudformation deploy `
    --template-file infrastructure\cloudformation\documentdb.yaml `
    --stack-name "$PROJECT_NAME-documentdb" `
    --parameter-overrides `
        ProjectName=$PROJECT_NAME `
        MasterUsername=$env:DOCUMENTDB_USERNAME `
        MasterUserPassword=$DOCUMENTDB_PASSWORD `
    --capabilities CAPABILITY_NAMED_IAM `
    --region $AWS_REGION

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to deploy DocumentDB cluster"
    exit 1
}

Write-Host ""
Write-Host "⚡ Deploying DynamoDB table..." -ForegroundColor Yellow
aws cloudformation deploy `
    --template-file infrastructure\cloudformation\dynamodb.yaml `
    --stack-name "$PROJECT_NAME-dynamodb" `
    --parameter-overrides ProjectName=$PROJECT_NAME `
    --capabilities CAPABILITY_NAMED_IAM `
    --region $AWS_REGION

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to deploy DynamoDB table"
    exit 1
}

Write-Host ""
Write-Host "🐳 Deploying ECS cluster..." -ForegroundColor Yellow
aws cloudformation deploy `
    --template-file infrastructure\cloudformation\ecs-cluster.yaml `
    --stack-name "$PROJECT_NAME-ecs" `
    --parameter-overrides ProjectName=$PROJECT_NAME `
    --capabilities CAPABILITY_NAMED_IAM `
    --region $AWS_REGION

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to deploy ECS cluster"
    exit 1
}

# Build and push Docker images
Write-Host ""
Write-Host "🐳 Building and pushing Docker images..." -ForegroundColor Yellow

# Get ECR repository URIs from CloudFormation outputs
try {
    $ECR_REPO_PRODUCER = (aws cloudformation describe-stacks `
        --stack-name "$PROJECT_NAME-ecs" `
        --query 'Stacks[0].Outputs[?OutputKey==`DataProducerECRRepository`].OutputValue' `
        --output text `
        --region $AWS_REGION)

    $ECR_REPO_TESTER = (aws cloudformation describe-stacks `
        --stack-name "$PROJECT_NAME-ecs" `
        --query 'Stacks[0].Outputs[?OutputKey==`TestRunnerECRRepository`].OutputValue' `
        --output text `
        --region $AWS_REGION)

    $ECR_REPO_AGGREGATOR = (aws cloudformation describe-stacks `
        --stack-name "$PROJECT_NAME-ecs" `
        --query 'Stacks[0].Outputs[?OutputKey==`ResultsAggregatorECRRepository`].OutputValue' `
        --output text `
        --region $AWS_REGION)
} catch {
    Write-Error "Failed to get ECR repository URIs"
    exit 1
}

# Login to ECR
Write-Host "Logging into ECR..." -ForegroundColor Cyan
$ECR_BASE = $ECR_REPO_PRODUCER.Split('/')[0]
aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ECR_BASE

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to login to ECR"
    exit 1
}

# Build and push data producer image
Write-Host "Building data producer image..." -ForegroundColor Cyan
docker build -t "$PROJECT_NAME-data-producer" .\docker\data-producer\
docker tag "$PROJECT_NAME-data-producer:latest" "$ECR_REPO_PRODUCER:latest"
docker push "$ECR_REPO_PRODUCER:latest"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to build/push data producer image"
    exit 1
}

# Build and push test runner image
Write-Host "Building test runner image..." -ForegroundColor Cyan
docker build -t "$PROJECT_NAME-test-runner" .\docker\test-runner\
docker tag "$PROJECT_NAME-test-runner:latest" "$ECR_REPO_TESTER:latest"
docker push "$ECR_REPO_TESTER:latest"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to build/push test runner image"
    exit 1
}

# Build and push results aggregator image
Write-Host "Building results aggregator image..." -ForegroundColor Cyan
docker build -t "$PROJECT_NAME-results-aggregator" .\docker\results-aggregator\
docker tag "$PROJECT_NAME-results-aggregator:latest" "$ECR_REPO_AGGREGATOR:latest"
docker push "$ECR_REPO_AGGREGATOR:latest"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to build/push results aggregator image"
    exit 1
}

# Update environment file with deployment outputs
Write-Host ""
Write-Host "📝 Updating environment configuration..." -ForegroundColor Yellow

try {
    # Get VPC information for third-party setup
    $VPC_ID = (aws cloudformation describe-stacks `
        --stack-name "$PROJECT_NAME-networking" `
        --query 'Stacks[0].Outputs[?OutputKey==`VPCId`].OutputValue' `
        --output text `
        --region $AWS_REGION)

    $PRIVATE_SUBNETS = (aws cloudformation describe-stacks `
        --stack-name "$PROJECT_NAME-networking" `
        --query 'Stacks[0].Outputs[?OutputKey==`PrivateSubnets`].OutputValue' `
        --output text `
        --region $AWS_REGION)

    $ECS_SECURITY_GROUP = (aws cloudformation describe-stacks `
        --stack-name "$PROJECT_NAME-ecs" `
        --query 'Stacks[0].Outputs[?OutputKey==`ECSSecurityGroup`].OutputValue' `
        --output text `
        --region $AWS_REGION)

    # Update .env file
    $envContent = Get-Content $ConfigFile
    $envContent = $envContent -replace "AWS_ACCOUNT_ID=.*", "AWS_ACCOUNT_ID=$AWS_ACCOUNT_ID"
    $envContent = $envContent -replace "ECS_SUBNETS=.*", "ECS_SUBNETS=$PRIVATE_SUBNETS"
    $envContent = $envContent -replace "ECS_SECURITY_GROUPS=.*", "ECS_SECURITY_GROUPS=$ECS_SECURITY_GROUP"
    $envContent = $envContent -replace "RESULTS_BUCKET_NAME=.*", "RESULTS_BUCKET_NAME=$PROJECT_NAME-results-$AWS_ACCOUNT_ID"
    $envContent | Set-Content $ConfigFile

} catch {
    Write-Warning "Failed to update environment file automatically. Please update manually."
}

Write-Host ""
Write-Host "✅ Deployment completed successfully!" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Next steps:" -ForegroundColor Cyan
Write-Host "1. Configure third-party data stores (MongoDB Atlas, Couchbase Capella)"
Write-Host "2. Update connection strings in config\.env"
Write-Host "3. Run performance tests: .\scripts\run_tests.ps1"
Write-Host ""
Write-Host "🔗 Useful information:" -ForegroundColor Cyan
Write-Host "VPC ID: $VPC_ID"
Write-Host "Private Subnets: $PRIVATE_SUBNETS"
Write-Host "ECS Security Group: $ECS_SECURITY_GROUP"
Write-Host ""
Write-Host "💡 Use these details to configure network access for third-party services." -ForegroundColor Yellow
