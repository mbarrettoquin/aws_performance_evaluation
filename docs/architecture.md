# Architecture Overview

## High-Level Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Data Producer │    │   MSK Cluster   │    │   Data Stores   │
│   (ECS Fargate) │───▶│  (2 t3.small)   │───▶│   - DocumentDB  │
│                 │    │                 │    │   - DynamoDB    │
└─────────────────┘    └─────────────────┘    │   - MongoDB     │
                                              │   - Couchbase   │
                                              └─────────────────┘
                                                       │
┌─────────────────┐    ┌─────────────────┐           │
│     Results     │◀───│  Test Runners   │◀──────────┘
│   (S3 Bucket)   │    │  (ECS Fargate)  │
│                 │    │                 │
└─────────────────┘    └─────────────────┘
```

## Components

### 1. Data Producer (ECS Fargate)
- **Purpose**: Generate and stream synthetic data to MSK
- **Specifications**: 
  - 1 vCPU, 2GB RAM
  - Produces 100,000 JSON documents with 300 fields each
  - Configurable throughput rate
- **Output**: Streams to MSK topic `performance-test-data`

### 2. MSK Cluster
- **Purpose**: Managed Kafka service for data streaming
- **Specifications**:
  - 2 kafka.t3.small brokers (minimal for cost)
  - 1 AZ deployment (test environment)
  - Apache Kafka 2.8.1
- **Topics**: 
  - `performance-test-data` (3 partitions, replication factor 2)

### 3. Data Stores

#### AWS DocumentDB
- **Instance**: 1 db.t3.medium
- **Storage**: 10GB, auto-scaling enabled
- **Connection**: Via MongoDB-compatible driver

#### AWS DynamoDB
- **Mode**: On-demand billing
- **Partition Key**: `document_id`
- **Indexes**: GSI on `timestamp` for query tests

#### MongoDB Atlas
- **Tier**: M10 (2GB RAM, 10GB storage)
- **Region**: Same as AWS resources
- **Features**: Basic monitoring included

#### Couchbase Capella
- **Tier**: Smallest available (2GB RAM, 20GB storage)
- **Services**: Data + Query services enabled
- **Indexes**: Primary index + secondary on timestamp

### 4. Test Runners (ECS Fargate)
- **Purpose**: Execute performance tests against each data store
- **Specifications**: 2 vCPU, 4GB RAM per runner
- **Parallelism**: 1 runner per data store
- **Tests Executed**:
  1. Write performance (consume from MSK)
  2. Read by key (100k random lookups)
  3. Read by query (complex queries)
  4. Replication lag measurement

### 5. Results Storage (S3)
- **Purpose**: Store raw metrics and generated reports
- **Structure**:
  ```
  s3://perf-test-results-{account-id}/
  ├── raw-metrics/
  │   ├── {datastore}/{timestamp}/
  │   └── {test-type}-metrics.json
  ├── reports/
  │   ├── comparative-analysis.html
  │   └── {timestamp}-summary.json
  └── charts/
      ├── latency-comparison.png
      └── throughput-comparison.png
  ```

## Network Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        VPC (10.0.0.0/16)                   │
│                                                             │
│  ┌─────────────────────┐    ┌─────────────────────────────┐ │
│  │   Public Subnets    │    │      Private Subnets        │ │
│  │   (10.0.1.0/24)     │    │     (10.0.10.0/24)         │ │
│  │                     │    │                             │ │
│  │  - NAT Gateway      │    │  - MSK Brokers              │ │
│  │  - Internet Gateway │    │  - DocumentDB               │ │
│  └─────────────────────┘    │  - ECS Tasks                │ │
│                             │                             │ │
│                             └─────────────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

## Security Groups

### MSK Security Group
- **Inbound**: Port 9092 from ECS security group
- **Outbound**: All traffic

### DocumentDB Security Group  
- **Inbound**: Port 27017 from ECS security group
- **Outbound**: All traffic

### ECS Security Group
- **Inbound**: None (outbound-only tasks)
- **Outbound**: All traffic

## Data Flow

1. **Data Generation**: ECS producer creates 100k JSON documents
2. **Streaming**: Documents sent to MSK topic with configurable rate
3. **Consumption**: Each data store has dedicated consumer
4. **Storage**: Documents written to respective data stores
5. **Testing**: Performance tests execute against populated stores
6. **Metrics**: Results collected and sent to S3
7. **Reporting**: Aggregated analysis generated

## Cost Estimation (Monthly)

| Component | Cost (USD) |
|-----------|------------|
| MSK (2 t3.small) | ~$150 |
| DocumentDB (1 t3.medium) | ~$85 |
| DynamoDB (on-demand, light usage) | ~$5 |
| ECS Fargate (intermittent) | ~$20 |
| S3 Storage | ~$5 |
| Data Transfer | ~$10 |
| **Total AWS** | **~$275** |
| MongoDB Atlas M10 | ~$57 |
| Couchbase Capella (smallest) | ~$150 |
| **Grand Total** | **~$482** |

**Note**: Costs assume test runs 2-3 times per week. Actual costs may vary based on usage patterns.
