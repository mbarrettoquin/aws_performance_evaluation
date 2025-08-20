"""
Core configuration settings for the performance evaluation framework.
"""

import os
from dataclasses import dataclass
from typing import Dict, Any


@dataclass
class AWSConfig:
    """AWS-specific configuration."""
    region: str = os.getenv("AWS_REGION", "us-east-1")
    account_id: str = os.getenv("AWS_ACCOUNT_ID", "")
    
    # MSK Configuration
    msk_cluster_name: str = os.getenv("MSK_CLUSTER_NAME", "perf-test-cluster")
    msk_topic_name: str = os.getenv("MSK_TOPIC_NAME", "performance-test-data")
    
    # DocumentDB Configuration
    documentdb_cluster_identifier: str = os.getenv("DOCUMENTDB_CLUSTER_ID", "perf-test-docdb")
    documentdb_username: str = os.getenv("DOCUMENTDB_USERNAME", "perftest")
    documentdb_password: str = os.getenv("DOCUMENTDB_PASSWORD", "")
    
    # DynamoDB Configuration
    dynamodb_table_name: str = os.getenv("DYNAMODB_TABLE_NAME", "PerformanceTestTable")
    
    # S3 Configuration
    results_bucket_name: str = os.getenv("RESULTS_BUCKET_NAME", f"perf-test-results-{account_id}")


@dataclass
class ThirdPartyConfig:
    """Third-party data store configuration."""
    
    # MongoDB Atlas
    mongodb_atlas_connection_string: str = os.getenv("MONGODB_ATLAS_CONNECTION_STRING", "")
    mongodb_database_name: str = os.getenv("MONGODB_DATABASE_NAME", "performance_test")
    mongodb_collection_name: str = os.getenv("MONGODB_COLLECTION_NAME", "test_documents")
    
    # Couchbase Capella
    couchbase_connection_string: str = os.getenv("COUCHBASE_CONNECTION_STRING", "")
    couchbase_username: str = os.getenv("COUCHBASE_USERNAME", "")
    couchbase_password: str = os.getenv("COUCHBASE_PASSWORD", "")
    couchbase_bucket_name: str = os.getenv("COUCHBASE_BUCKET_NAME", "performance_test")


@dataclass
class TestConfig:
    """Test execution configuration."""
    
    # Data generation
    total_documents: int = int(os.getenv("TOTAL_DOCUMENTS", "100000"))
    fields_per_document: int = int(os.getenv("FIELDS_PER_DOCUMENT", "300"))
    producer_batch_size: int = int(os.getenv("PRODUCER_BATCH_SIZE", "1000"))
    producer_rate_limit: int = int(os.getenv("PRODUCER_RATE_LIMIT", "1000"))  # docs/second
    
    # Test execution
    read_sample_size: int = int(os.getenv("READ_SAMPLE_SIZE", "10000"))
    query_sample_size: int = int(os.getenv("QUERY_SAMPLE_SIZE", "1000"))
    concurrent_readers: int = int(os.getenv("CONCURRENT_READERS", "10"))
    test_timeout_seconds: int = int(os.getenv("TEST_TIMEOUT_SECONDS", "3600"))
    
    # Metrics collection
    metrics_collection_interval: int = int(os.getenv("METRICS_INTERVAL", "5"))  # seconds


@dataclass
class ECSConfig:
    """ECS task configuration."""
    cluster_name: str = os.getenv("ECS_CLUSTER_NAME", "perf-test-cluster")
    task_cpu: str = os.getenv("ECS_TASK_CPU", "1024")
    task_memory: str = os.getenv("ECS_TASK_MEMORY", "2048")
    subnets: list = os.getenv("ECS_SUBNETS", "").split(",")
    security_groups: list = os.getenv("ECS_SECURITY_GROUPS", "").split(",")


class Settings:
    """Main settings class that combines all configuration."""
    
    def __init__(self):
        self.aws = AWSConfig()
        self.third_party = ThirdPartyConfig()
        self.test = TestConfig()
        self.ecs = ECSConfig()
        self.project_name = os.getenv("PROJECT_NAME", "aws-perf-eval")
    
    def validate(self) -> bool:
        """Validate that all required settings are present."""
        required_settings = [
            self.aws.account_id,
            self.aws.documentdb_password,
            self.third_party.mongodb_atlas_connection_string,
            self.third_party.couchbase_connection_string,
        ]
        
        missing = [setting for setting in required_settings if not setting]
        if missing:
            raise ValueError(f"Missing required settings: {missing}")
        
        return True
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert settings to dictionary for serialization."""
        return {
            "aws": self.aws.__dict__,
            "third_party": self.third_party.__dict__,
            "test": self.test.__dict__,
            "ecs": self.ecs.__dict__,
            "project_name": self.project_name,
        }


# Global settings instance
settings = Settings()
