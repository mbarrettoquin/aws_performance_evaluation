# AWS Performance Evaluation Framework - PowerShell Test Execution Script
# This script runs performance tests against all configured data stores

param(
    [string]$DataStore = "all",
    [int]$Documents = 0,
    [int]$Fields = 0,
    [string]$ConfigFile = "config\.env",
    [switch]$Help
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

# Show help
if ($Help) {
    Write-Host "Usage: .\scripts\run_tests.ps1 [OPTIONS]" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Options:" -ForegroundColor Yellow
    Write-Host "  -DataStore STORE    Run tests for specific data store (documentdb|dynamodb|mongodb|couchbase|all)"
    Write-Host "  -Documents NUM      Number of documents to test with (default: from config)"
    Write-Host "  -Fields NUM         Number of fields per document (default: from config)"
    Write-Host "  -ConfigFile PATH    Path to config file (default: config\.env)"
    Write-Host "  -Help               Show this help message"
    exit 0
}

# Load environment variables
Load-EnvFile -FilePath $ConfigFile

# Set defaults from environment if not provided
if ($Documents -eq 0) { $Documents = [int]$env:TOTAL_DOCUMENTS }
if ($Fields -eq 0) { $Fields = [int]$env:FIELDS_PER_DOCUMENT }

$PROJECT_NAME = $env:PROJECT_NAME
$AWS_REGION = $env:AWS_REGION
$ECS_CLUSTER_NAME = $env:ECS_CLUSTER_NAME

Write-Host "🧪 Starting Performance Tests" -ForegroundColor Green
Write-Host "Data Store: $DataStore" -ForegroundColor Cyan
Write-Host "Documents: $Documents" -ForegroundColor Cyan
Write-Host "Fields: $Fields" -ForegroundColor Cyan
Write-Host ""

# Get ECS cluster information
try {
    $CLUSTER_ARN = (aws ecs describe-clusters `
        --clusters $ECS_CLUSTER_NAME `
        --query 'clusters[0].clusterArn' `
        --output text `
        --region $AWS_REGION)

    if ($CLUSTER_ARN -eq "None" -or $LASTEXITCODE -ne 0) {
        throw "ECS cluster not found"
    }
} catch {
    Write-Error "Error: ECS cluster not found. Run .\scripts\deploy.ps1 first."
    exit 1
}

# Get task definition ARNs
try {
    $PRODUCER_TASK_DEF = (aws ecs describe-task-definition `
        --task-definition "$PROJECT_NAME-data-producer" `
        --query 'taskDefinition.taskDefinitionArn' `
        --output text `
        --region $AWS_REGION)

    $TESTER_TASK_DEF = (aws ecs describe-task-definition `
        --task-definition "$PROJECT_NAME-test-runner" `
        --query 'taskDefinition.taskDefinitionArn' `
        --output text `
        --region $AWS_REGION)

    $REPORTER_TASK_DEF = (aws ecs describe-task-definition `
        --task-definition "$PROJECT_NAME-results-aggregator" `
        --query 'taskDefinition.taskDefinitionArn' `
        --output text `
        --region $AWS_REGION)
} catch {
    Write-Error "Failed to get task definition ARNs"
    exit 1
}

# Create unique test run ID
$TEST_RUN_ID = Get-Date -Format "yyyyMMdd_HHmmss"
Write-Host "Test Run ID: $TEST_RUN_ID" -ForegroundColor Cyan

# Function to run ECS task
function Run-ECSTask {
    param(
        [string]$TaskDef,
        [string]$Environment,
        [string]$TaskName
    )
    
    Write-Host "Starting $TaskName..." -ForegroundColor Yellow
    
    try {
        $task_arn = (aws ecs run-task `
            --cluster $CLUSTER_ARN `
            --task-definition $TaskDef `
            --launch-type FARGATE `
            --network-configuration "awsvpcConfiguration={subnets=[$($env:ECS_SUBNETS)],securityGroups=[$($env:ECS_SECURITY_GROUPS)],assignPublicIp=DISABLED}" `
            --overrides "{`"containerOverrides`":[{`"name`":`"$TaskName`",`"environment`":[$Environment]}]}" `
            --query 'tasks[0].taskArn' `
            --output text `
            --region $AWS_REGION)
        
        if ($LASTEXITCODE -ne 0) { throw "Failed to start task" }
        
        Write-Host "Task ARN: $task_arn" -ForegroundColor Cyan
        
        # Wait for task to complete
        Write-Host "Waiting for $TaskName to complete..." -ForegroundColor Yellow
        aws ecs wait tasks-stopped `
            --cluster $CLUSTER_ARN `
            --tasks $task_arn `
            --region $AWS_REGION
        
        # Check exit code
        $exit_code = (aws ecs describe-tasks `
            --cluster $CLUSTER_ARN `
            --tasks $task_arn `
            --query 'tasks[0].containers[0].exitCode' `
            --output text `
            --region $AWS_REGION)
        
        if ($exit_code -ne "0") {
            Write-Host "❌ $TaskName failed with exit code: $exit_code" -ForegroundColor Red
            return $false
        } else {
            Write-Host "✅ $TaskName completed successfully" -ForegroundColor Green
            return $true
        }
    } catch {
        Write-Host "❌ $TaskName failed: $_" -ForegroundColor Red
        return $false
    }
}

# Step 1: Generate and produce data to MSK
Write-Host ""
Write-Host "📊 Step 1: Generating and producing test data..." -ForegroundColor Yellow

$producer_env = @"
{`"name`":`"TEST_RUN_ID`",`"value`":`"$TEST_RUN_ID`"},
{`"name`":`"TOTAL_DOCUMENTS`",`"value`":`"$Documents`"},
{`"name`":`"FIELDS_PER_DOCUMENT`",`"value`":`"$Fields`"},
{`"name`":`"MSK_TOPIC_NAME`",`"value`":`"$($env:MSK_TOPIC_NAME)`"},
{`"name`":`"PRODUCER_BATCH_SIZE`",`"value`":`"$($env:PRODUCER_BATCH_SIZE)`"},
{`"name`":`"PRODUCER_RATE_LIMIT`",`"value`":`"$($env:PRODUCER_RATE_LIMIT)`"}
"@

if (-not (Run-ECSTask -TaskDef $PRODUCER_TASK_DEF -Environment $producer_env -TaskName "data-producer")) {
    Write-Error "❌ Data production failed. Exiting."
    exit 1
}

# Step 2: Run performance tests
Write-Host ""
Write-Host "🏃 Step 2: Running performance tests..." -ForegroundColor Yellow

# Define data stores to test
$datastores = switch ($DataStore.ToLower()) {
    "documentdb" { @("documentdb") }
    "dynamodb" { @("dynamodb") }
    "mongodb" { @("mongodb") }
    "couchbase" { @("couchbase") }
    "all" { @("documentdb", "dynamodb", "mongodb", "couchbase") }
    default { 
        Write-Error "❌ Invalid datastore: $DataStore"
        Write-Host "Valid options: documentdb, dynamodb, mongodb, couchbase, all"
        exit 1
    }
}

# Run tests for each data store
foreach ($ds in $datastores) {
    Write-Host ""
    Write-Host "Testing $ds..." -ForegroundColor Yellow
    
    $tester_env = @"
{`"name`":`"TEST_RUN_ID`",`"value`":`"$TEST_RUN_ID`"},
{`"name`":`"DATASTORE`",`"value`":`"$ds`"},
{`"name`":`"TOTAL_DOCUMENTS`",`"value`":`"$Documents`"},
{`"name`":`"READ_SAMPLE_SIZE`",`"value`":`"$($env:READ_SAMPLE_SIZE)`"},
{`"name`":`"QUERY_SAMPLE_SIZE`",`"value`":`"$($env:QUERY_SAMPLE_SIZE)`"},
{`"name`":`"CONCURRENT_READERS`",`"value`":`"$($env:CONCURRENT_READERS)`"}
"@
    
    if (-not (Run-ECSTask -TaskDef $TESTER_TASK_DEF -Environment $tester_env -TaskName "test-runner")) {
        Write-Host "⚠️ Tests for $ds failed, continuing with other data stores..." -ForegroundColor Yellow
    }
}

# Step 3: Generate reports
Write-Host ""
Write-Host "📈 Step 3: Generating performance reports..." -ForegroundColor Yellow

$datastores_string = $datastores -join ","
$report_env = @"
{`"name`":`"TEST_RUN_ID`",`"value`":`"$TEST_RUN_ID`"},
{`"name`":`"DATASTORES`",`"value`":`"$datastores_string`"}
"@

if (-not (Run-ECSTask -TaskDef $REPORTER_TASK_DEF -Environment $report_env -TaskName "results-aggregator")) {
    Write-Host "⚠️ Report generation failed, but raw results are available in S3" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "🎉 Performance tests completed!" -ForegroundColor Green
Write-Host ""
Write-Host "📊 Results available at:" -ForegroundColor Cyan
Write-Host "S3 Bucket: s3://$($env:RESULTS_BUCKET_NAME)/"
Write-Host "Test Run ID: $TEST_RUN_ID"
Write-Host ""
Write-Host "🔍 To view results:" -ForegroundColor Yellow
Write-Host "aws s3 ls s3://$($env:RESULTS_BUCKET_NAME)/reports/$TEST_RUN_ID/ --recursive"
Write-Host "aws s3 sync s3://$($env:RESULTS_BUCKET_NAME)/reports/$TEST_RUN_ID/ .\results\"
