# Setup and Deployment Guide

## Prerequisites

1. **AWS Account** with administrative access
2. **AWS CLI** configured with appropriate credentials
3. **Docker** installed and running
4. **Python 3.9+** installed locally

## Initial Setup

### 1. Configure AWS Credentials
```bash
aws configure
# Enter your Access Key ID, Secret Access Key, and preferred region
```

### 2. Set Environment Variables
```bash
# Copy and modify environment template
cp config/env.template config/.env

# Edit the following variables in config/.env:
# AWS_REGION=us-east-1
# PROJECT_NAME=aws-perf-eval
# MSK_CLUSTER_NAME=perf-test-cluster
# MONGODB_ATLAS_CONNECTION_STRING=mongodb+srv://...
# COUCHBASE_CONNECTION_STRING=couchbases://...
```

### 3. Deploy Infrastructure

```bash
# Make scripts executable
chmod +x scripts/*.sh

# Deploy all infrastructure
./scripts/deploy.sh
```

This will create:
- VPC and networking components
- MSK cluster (2 t3.small brokers)
- DocumentDB cluster (1 t3.medium instance)
- DynamoDB table
- ECS cluster and task definitions
- S3 bucket for results

### 4. Configure Third-Party Data Stores

#### MongoDB Atlas
1. Create account at [cloud.mongodb.com](https://cloud.mongodb.com)
2. Create M10 cluster
3. Whitelist ECS subnets in Network Access
4. Create database user and get connection string
5. Update `MONGODB_ATLAS_CONNECTION_STRING` in config/.env

#### Couchbase Capella
1. Create account at [cloud.couchbase.com](https://cloud.couchbase.com)
2. Create smallest available cluster
3. Configure network access for ECS subnets
4. Create bucket and user credentials
5. Update `COUCHBASE_CONNECTION_STRING` in config/.env

## Running Tests

```bash
# Run performance tests for all data stores
./scripts/run_tests.sh

# Run tests for specific data store
./scripts/run_tests.sh --datastore documentdb

# Run with custom test parameters
./scripts/run_tests.sh --documents 50000 --fields 150
```

## Viewing Results

Results are stored in S3 bucket: `{PROJECT_NAME}-results-{AWS_ACCOUNT_ID}`

- Raw metrics: `s3://bucket/raw-metrics/`
- Aggregated reports: `s3://bucket/reports/`
- Performance charts: `s3://bucket/charts/`

## Cleanup

```bash
# Remove all AWS resources
./scripts/cleanup.sh
```

**Note:** Third-party resources (MongoDB Atlas, Couchbase Capella) must be deleted manually from their respective consoles.

## Troubleshooting

### Common Issues

1. **MSK connectivity**: Ensure security groups allow traffic on port 9092
2. **DocumentDB access**: Check VPC security groups and subnet routing
3. **ECS task failures**: Check CloudWatch logs for container errors
4. **Third-party timeouts**: Verify network access configuration

### Useful Commands

```bash
# Check MSK cluster status
aws kafka describe-cluster --cluster-arn $(aws kafka list-clusters --query 'ClusterInfoList[0].ClusterArn' --output text)

# View ECS task logs
aws logs get-log-events --log-group-name /ecs/perf-test-tasks --log-stream-name <stream-name>

# List S3 results
aws s3 ls s3://{PROJECT_NAME}-results-{AWS_ACCOUNT_ID}/ --recursive
```
