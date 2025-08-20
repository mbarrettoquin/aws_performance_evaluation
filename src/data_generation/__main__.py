#!/usr/bin/env python3
"""
Main entry point for data producer container.
"""

import asyncio
import os
import sys
from typing import Optional

# Add the project root to Python path
sys.path.insert(0, '/app')

from src.data_generation.data_producer import DataProducer
from src.data_generation.document_generator import DocumentGenerator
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
    """Main entry point for data producer."""
    try:
        # Get configuration from environment
        kafka_servers = os.getenv('KAFKA_BOOTSTRAP_SERVERS')
        topic_name = os.getenv('TOPIC_NAME', 'performance-test')
        message_count = int(os.getenv('MESSAGE_COUNT', '10000'))
        messages_per_second = int(os.getenv('MESSAGES_PER_SECOND', '100'))
        
        if not kafka_servers:
            logger.error("KAFKA_BOOTSTRAP_SERVERS environment variable is required")
            sys.exit(1)
        
        logger.info("Starting data producer",
                   kafka_servers=kafka_servers,
                   topic_name=topic_name,
                   message_count=message_count,
                   messages_per_second=messages_per_second)
        
        # Create document generator
        doc_generator = DocumentGenerator()
        
        # Create data producer
        producer = DataProducer(
            bootstrap_servers=kafka_servers,
            topic_name=topic_name
        )
        
        # Generate test documents
        logger.info("Generating test documents", count=message_count)
        documents = doc_generator.generate_batch(message_count)
        
        # Connect and produce data
        await producer.connect()
        
        try:
            await producer.produce_documents(
                documents=documents,
                rate_limit_per_second=messages_per_second
            )
            
            # Get final statistics
            stats = producer.get_statistics()
            logger.info("Data production completed", stats=stats)
            
        finally:
            await producer.disconnect()
        
        logger.info("Data producer finished successfully")
        
    except Exception as e:
        logger.error("Data producer failed", error=str(e), exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
