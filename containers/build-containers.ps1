# Build and push Docker images to ECR
# PowerShell script for Windows environments

param(
    [string]$ProjectName = "aws-performance-evaluation",
    [string]$AwsRegion = "us-east-1",
    [Parameter(Mandatory=$true)]
    [string]$AwsAccountId
)

$ErrorActionPreference = "Stop"

$EcrRegistry = "$AwsAccountId.dkr.ecr.$AwsRegion.amazonaws.com"

Write-Host "Building and pushing Docker images for $ProjectName" -ForegroundColor Green

# Login to ECR
Write-Host "Logging in to ECR..." -ForegroundColor Yellow
$LoginCommand = aws ecr get-login-password --region $AwsRegion
$LoginCommand | docker login --username AWS --password-stdin $EcrRegistry

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to login to ECR"
    exit 1
}

# Build and push data producer
Write-Host "Building data producer container..." -ForegroundColor Yellow
docker build -f containers/Dockerfile.producer -t "$ProjectName-data-producer" .

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to build data producer container"
    exit 1
}

Write-Host "Tagging and pushing data producer..." -ForegroundColor Yellow
docker tag "$ProjectName-data-producer:latest" "$EcrRegistry/$ProjectName-data-producer:latest"
docker push "$EcrRegistry/$ProjectName-data-producer:latest"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to push data producer container"
    exit 1
}

# Build and push performance tester
Write-Host "Building performance tester container..." -ForegroundColor Yellow
docker build -f containers/Dockerfile.tester -t "$ProjectName-performance-tester" .

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to build performance tester container"
    exit 1
}

Write-Host "Tagging and pushing performance tester..." -ForegroundColor Yellow
docker tag "$ProjectName-performance-tester:latest" "$EcrRegistry/$ProjectName-performance-tester:latest"
docker push "$EcrRegistry/$ProjectName-performance-tester:latest"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to push performance tester container"
    exit 1
}

# Build and push results aggregator
Write-Host "Building results aggregator container..." -ForegroundColor Yellow
docker build -f containers/Dockerfile.aggregator -t "$ProjectName-results-aggregator" .

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to build results aggregator container"
    exit 1
}

Write-Host "Tagging and pushing results aggregator..." -ForegroundColor Yellow
docker tag "$ProjectName-results-aggregator:latest" "$EcrRegistry/$ProjectName-results-aggregator:latest"
docker push "$EcrRegistry/$ProjectName-results-aggregator:latest"

if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to push results aggregator container"
    exit 1
}

Write-Host "All containers built and pushed successfully!" -ForegroundColor Green
Write-Host "Images available at:" -ForegroundColor Green
Write-Host "  $EcrRegistry/$ProjectName-data-producer:latest"
Write-Host "  $EcrRegistry/$ProjectName-performance-tester:latest"
Write-Host "  $EcrRegistry/$ProjectName-results-aggregator:latest"
