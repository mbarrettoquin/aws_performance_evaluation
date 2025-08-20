# AWS Performance Evaluation Framework - PowerShell Cleanup Script
# This script removes all AWS resources created by the framework

param(
    [string]$ConfigFile = "config\.env",
    [switch]$Force
)

# Function to load environment variables from .env file
function Load-EnvFile {
    param([string]$FilePath)
    
    if (-not (Test-Path $FilePath)) {
        Write-Error "Error: $FilePath file not found."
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

# Load environment variables
Load-EnvFile -FilePath $ConfigFile

$PROJECT_NAME = $env:PROJECT_NAME
$AWS_REGION = $env:AWS_REGION
$AWS_ACCOUNT_ID = $env:AWS_ACCOUNT_ID

Write-Host "🧹 Starting cleanup of AWS Performance Evaluation Framework..." -ForegroundColor Red
Write-Host "Project: $PROJECT_NAME" -ForegroundColor Cyan
Write-Host "Region: $AWS_REGION" -ForegroundColor Cyan
Write-Host ""

# Confirmation prompt
if (-not $Force) {
    $confirm = Read-Host "⚠️ This will DELETE ALL AWS resources for this project. Are you sure? (yes/no)"
    if ($confirm -ne "yes") {
        Write-Host "Cleanup cancelled." -ForegroundColor Yellow
        exit 0
    }
}

Write-Host ""
Write-Host "🗑️ Removing AWS resources..." -ForegroundColor Red

# Function to safely delete CloudFormation stack
function Delete-Stack {
    param(
        [string]$StackName,
        [string]$Description
    )
    
    Write-Host "Deleting $Description..." -ForegroundColor Yellow
    
    try {
        $null = (aws cloudformation describe-stacks --stack-name $StackName --region $AWS_REGION 2>$null)
        if ($LASTEXITCODE -eq 0) {
            aws cloudformation delete-stack --stack-name $StackName --region $AWS_REGION
            Write-Host "Waiting for $StackName deletion to complete..." -ForegroundColor Cyan
            aws cloudformation wait stack-delete-complete --stack-name $StackName --region $AWS_REGION 2>$null
            Write-Host "✅ $Description deleted" -ForegroundColor Green
        } else {
            Write-Host "ℹ️ $Description doesn't exist or already deleted" -ForegroundColor Blue
        }
    } catch {
        Write-Host "ℹ️ $Description doesn't exist or already deleted" -ForegroundColor Blue
    }
}

# Function to empty and delete S3 bucket
function Cleanup-S3Bucket {
    param([string]$BucketName)
    
    Write-Host "Cleaning up S3 bucket: $BucketName..." -ForegroundColor Yellow
    
    try {
        $null = (aws s3api head-bucket --bucket $BucketName --region $AWS_REGION 2>$null)
        if ($LASTEXITCODE -eq 0) {
            # Empty bucket first
            Write-Host "Emptying S3 bucket..." -ForegroundColor Cyan
            aws s3 rm s3://$BucketName --recursive --region $AWS_REGION 2>$null
            
            # Delete bucket
            Write-Host "Deleting S3 bucket..." -ForegroundColor Cyan
            aws s3api delete-bucket --bucket $BucketName --region $AWS_REGION 2>$null
            Write-Host "✅ S3 bucket deleted" -ForegroundColor Green
        } else {
            Write-Host "ℹ️ S3 bucket doesn't exist or already deleted" -ForegroundColor Blue
        }
    } catch {
        Write-Host "ℹ️ S3 bucket doesn't exist or already deleted" -ForegroundColor Blue
    }
}

# Function to delete ECR repositories
function Cleanup-ECRRepositories {
    Write-Host "Cleaning up ECR repositories..." -ForegroundColor Yellow
    
    # List of repository names
    $repositories = @(
        "$PROJECT_NAME-data-producer",
        "$PROJECT_NAME-test-runner",
        "$PROJECT_NAME-results-aggregator"
    )
    
    foreach ($repo in $repositories) {
        try {
            $null = (aws ecr describe-repositories --repository-names $repo --region $AWS_REGION 2>$null)
            if ($LASTEXITCODE -eq 0) {
                Write-Host "Deleting ECR repository: $repo" -ForegroundColor Cyan
                aws ecr delete-repository --repository-name $repo --force --region $AWS_REGION 2>$null
            }
        } catch {
            # Repository doesn't exist, continue
        }
    }
    Write-Host "✅ ECR repositories cleaned up" -ForegroundColor Green
}

# Stop any running ECS tasks
Write-Host "Stopping running ECS tasks..." -ForegroundColor Yellow
try {
    $CLUSTER_ARN = (aws ecs describe-clusters `
        --clusters $env:ECS_CLUSTER_NAME `
        --query 'clusters[0].clusterArn' `
        --output text `
        --region $AWS_REGION 2>$null)

    if ($CLUSTER_ARN -ne "None" -and $LASTEXITCODE -eq 0) {
        # List and stop running tasks
        $running_tasks = (aws ecs list-tasks `
            --cluster $CLUSTER_ARN `
            --query 'taskArns' `
            --output text `
            --region $AWS_REGION 2>$null)
        
        if ($running_tasks -and $running_tasks -ne "None") {
            Write-Host "Stopping running tasks..." -ForegroundColor Cyan
            $running_tasks.Split() | ForEach-Object {
                aws ecs stop-task --cluster $CLUSTER_ARN --task $_ --region $AWS_REGION 2>$null
            }
        }
    }
} catch {
    # Cluster doesn't exist, continue
}

# Clean up S3 bucket (must be done before deleting ECS stack)
if ($AWS_ACCOUNT_ID) {
    Cleanup-S3Bucket -BucketName "$PROJECT_NAME-results-$AWS_ACCOUNT_ID"
}

# Clean up ECR repositories (must be done before deleting ECS stack)
Cleanup-ECRRepositories

# Delete stacks in reverse dependency order
Delete-Stack -StackName "$PROJECT_NAME-ecs" -Description "ECS cluster and task definitions"
Delete-Stack -StackName "$PROJECT_NAME-dynamodb" -Description "DynamoDB table"
Delete-Stack -StackName "$PROJECT_NAME-documentdb" -Description "DocumentDB cluster"
Delete-Stack -StackName "$PROJECT_NAME-msk" -Description "MSK cluster"
Delete-Stack -StackName "$PROJECT_NAME-networking" -Description "VPC and networking"

Write-Host ""
Write-Host "✅ AWS cleanup completed!" -ForegroundColor Green
Write-Host ""
Write-Host "⚠️ Manual cleanup required for:" -ForegroundColor Yellow
Write-Host "1. MongoDB Atlas cluster (delete from cloud.mongodb.com)"
Write-Host "2. Couchbase Capella cluster (delete from cloud.couchbase.com)"
Write-Host ""
Write-Host "💡 These third-party resources were not deleted automatically" -ForegroundColor Blue
Write-Host "   to prevent accidental data loss. Please delete them manually"
Write-Host "   from their respective consoles."
Write-Host ""
Write-Host "🧹 Local cleanup:" -ForegroundColor Cyan
Write-Host "   You may also want to remove:"
Write-Host "   - Docker images: docker rmi `$(docker images | Select-String $PROJECT_NAME | ForEach-Object { `$_.Line.Split()[2] })"
Write-Host "   - This project directory (if no longer needed)"
