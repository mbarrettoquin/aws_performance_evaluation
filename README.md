# AWS Performance Evaluation Framework

A containerized framework for evaluating data store performance when consuming streaming data from AWS MSK.

## Overview

This framework tests the performance of various data stores (AWS-native and third-party) by:
1. Producing synthetic streaming data to AWS MSK
2. Consuming data into different data stores
3. Running performance tests (write, read-by-key, read-by-query, replication)
4. Generating comparative performance reports

## Supported Data Stores

- **AWS Native:** DocumentDB, DynamoDB
- **Third-party:** MongoDB Atlas, Couchbase Capella

## Quick Start

1. **Prerequisites:** AWS CLI configured, Docker installed
2. **Deploy Infrastructure:** `./scripts/deploy.sh`
3. **Run Tests:** `./scripts/run_tests.sh`
4. **View Results:** Check S3 bucket for generated reports
5. **Cleanup:** `./scripts/cleanup.sh`

## Architecture

```
MSK Cluster → ECS Data Producer → Data Stores → ECS Test Runners → S3 Results
```

See [docs/architecture.md](docs/architecture.md) for detailed architecture overview.
