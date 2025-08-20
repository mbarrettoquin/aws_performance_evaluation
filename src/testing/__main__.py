#!/usr/bin/env python3
"""
Main entry point for performance tester container.
"""

import asyncio
import json
import os
import sys
from typing import Dict, Any

# Add the project root to Python path
sys.path.insert(0, '/app')

from src.testing.performance_tester import PerformanceTester, TestConfiguration
from src.testing.results_aggregator import ResultsAggregator
from src.config.settings import Settings
import structlog

# Configure logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


async def main():
    """Main entry point for performance tester."""
    try:
        # Get configuration from environment
        datastore_type = os.getenv('DATASTORE_TYPE')
        operation_type = os.getenv('OPERATION_TYPE')
        test_config_json = os.getenv('TEST_CONFIG', '{}')
        s3_bucket = os.getenv('S3_BUCKET')
        
        if not datastore_type:
            logger.error("DATASTORE_TYPE environment variable is required")
            sys.exit(1)
            
        if not operation_type:
            logger.error("OPERATION_TYPE environment variable is required")
            sys.exit(1)
            
        if not s3_bucket:
            logger.error("S3_BUCKET environment variable is required")
            sys.exit(1)
        
        # Parse test configuration
        try:
            test_config_dict = json.loads(test_config_json)
        except json.JSONDecodeError as e:
            logger.error("Invalid TEST_CONFIG JSON", error=str(e))
            sys.exit(1)
        
        logger.info("Starting performance test",
                   datastore_type=datastore_type,
                   operation_type=operation_type,
                   test_config=test_config_dict)
        
        # Create test configuration
        test_config = TestConfiguration(
            datastore_type=datastore_type,
            operation_type=operation_type,
            document_count=test_config_dict.get('document_count', 1000),
            batch_size=test_config_dict.get('batch_size', 100),
            concurrent_workers=test_config_dict.get('concurrent_workers', 4),
            test_duration_seconds=test_config_dict.get('test_duration_seconds', 300)
        )
        
        # Create and run performance tester
        tester = PerformanceTester(test_config)
        
        # Setup test environment
        if not await tester.setup():
            logger.error("Failed to setup performance test")
            sys.exit(1)
        
        try:
            # Run the test
            metrics = await tester.run_test()
            
            logger.info("Performance test completed",
                       operations_per_second=metrics.operations_per_second,
                       average_latency_ms=metrics.average_latency_ms,
                       error_rate=metrics.error_rate)
            
            # Upload results to S3
            results_aggregator = ResultsAggregator()
            results_aggregator.add_results([metrics])
            
            # Generate results filename
            from datetime import datetime
            timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            key_prefix = f"test-results/{timestamp}/{datastore_type}"
            
            upload_result = await results_aggregator.upload_to_s3(
                bucket_name=s3_bucket,
                key_prefix=key_prefix
            )
            
            logger.info("Results uploaded to S3", upload_result=upload_result)
            
        finally:
            await tester.teardown()
        
        logger.info("Performance tester finished successfully")
        
    except Exception as e:
        logger.error("Performance tester failed", error=str(e), exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
