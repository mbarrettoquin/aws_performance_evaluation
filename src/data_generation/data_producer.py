"""
MSK data producer for streaming test data.
"""

import asyncio
import json
import time
from typing import Dict, Any, Optional
from kafka import KafkaProducer
from kafka.errors import KafkaError
import structlog

from ..config.settings import settings
from .document_generator import DocumentGenerator

logger = structlog.get_logger(__name__)


class DataProducer:
    """Produces test data to MSK topics."""
    
    def __init__(self, bootstrap_servers: str, topic_name: str):
        """
        Initialize data producer.
        
        Args:
            bootstrap_servers: MSK bootstrap servers
            topic_name: Kafka topic to produce to
        """
        self.bootstrap_servers = bootstrap_servers
        self.topic_name = topic_name
        self.producer: Optional[KafkaProducer] = None
        self.document_generator = DocumentGenerator(fields_per_document=settings.test.fields_per_document)
        
        logger.info("DataProducer initialized", 
                   bootstrap_servers=bootstrap_servers, 
                   topic_name=topic_name)
    
    def _create_producer(self) -> KafkaProducer:
        """Create and configure Kafka producer."""
        return KafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, default=str).encode('utf-8'),
            key_serializer=lambda k: k.encode('utf-8') if k else None,
            batch_size=16384,
            linger_ms=10,
            buffer_memory=33554432,
            max_request_size=1048576,
            retries=3,
            acks='all',
            compression_type='gzip'
        )
    
    async def produce_test_data(self, total_documents: int, batch_size: int = 1000, 
                               rate_limit: int = 1000) -> Dict[str, Any]:
        """
        Produce test data to MSK topic.
        
        Args:
            total_documents: Total number of documents to produce
            batch_size: Documents per batch
            rate_limit: Maximum documents per second
            
        Returns:
            Production statistics
        """
        logger.info("Starting data production", 
                   total_documents=total_documents,
                   batch_size=batch_size,
                   rate_limit=rate_limit)
        
        self.producer = self._create_producer()
        
        stats = {
            'total_sent': 0,
            'total_failed': 0,
            'batches_sent': 0,
            'start_time': time.time(),
            'end_time': None,
            'throughput_per_second': 0
        }
        
        try:
            documents_sent = 0
            batch_start_time = time.time()
            
            # Calculate delay between batches for rate limiting
            delay_per_batch = batch_size / rate_limit if rate_limit > 0 else 0
            
            while documents_sent < total_documents:
                remaining = total_documents - documents_sent
                current_batch_size = min(batch_size, remaining)
                
                # Generate batch
                documents = self.document_generator.generate_batch(
                    current_batch_size, 
                    documents_sent
                )
                
                # Send batch
                batch_failures = await self._send_batch(documents)
                
                documents_sent += current_batch_size
                stats['total_sent'] += (current_batch_size - batch_failures)
                stats['total_failed'] += batch_failures
                stats['batches_sent'] += 1
                
                # Rate limiting
                if delay_per_batch > 0:
                    elapsed = time.time() - batch_start_time
                    if elapsed < delay_per_batch:
                        await asyncio.sleep(delay_per_batch - elapsed)
                
                batch_start_time = time.time()
                
                # Progress logging
                if stats['batches_sent'] % 10 == 0:
                    progress = (documents_sent / total_documents) * 100
                    logger.info("Production progress", 
                               progress_percent=f"{progress:.1f}%",
                               documents_sent=documents_sent,
                               batches_sent=stats['batches_sent'])
            
            stats['end_time'] = time.time()
            stats['throughput_per_second'] = stats['total_sent'] / (stats['end_time'] - stats['start_time'])
            
            logger.info("Data production completed", **stats)
            return stats
            
        except Exception as e:
            logger.error("Data production failed", error=str(e))
            raise
        finally:
            if self.producer:
                self.producer.close()
    
    async def _send_batch(self, documents: list) -> int:
        """
        Send a batch of documents to Kafka.
        
        Args:
            documents: List of documents to send
            
        Returns:
            Number of failed sends
        """
        failures = 0
        
        for doc in documents:
            try:
                # Use document_id as key for partitioning
                key = doc.get('document_id')
                
                future = self.producer.send(
                    self.topic_name,
                    value=doc,
                    key=key
                )
                
                # Don't wait for individual sends to maintain throughput
                # Errors will be logged by the producer
                
            except KafkaError as e:
                logger.warning("Failed to send document", 
                              document_id=doc.get('document_id'),
                              error=str(e))
                failures += 1
            except Exception as e:
                logger.error("Unexpected error sending document",
                            document_id=doc.get('document_id'),
                            error=str(e))
                failures += 1
        
        # Flush the batch
        try:
            self.producer.flush(timeout=30)
        except Exception as e:
            logger.error("Failed to flush producer", error=str(e))
            failures += len(documents)
        
        return failures


async def main():
    """Main entry point for data producer container."""
    import os
    
    # Get configuration from environment
    test_run_id = os.getenv('TEST_RUN_ID', 'default')
    total_documents = int(os.getenv('TOTAL_DOCUMENTS', '100000'))
    fields_per_document = int(os.getenv('FIELDS_PER_DOCUMENT', '300'))
    batch_size = int(os.getenv('PRODUCER_BATCH_SIZE', '1000'))
    rate_limit = int(os.getenv('PRODUCER_RATE_LIMIT', '1000'))
    
    # MSK configuration
    bootstrap_servers = os.getenv('MSK_BOOTSTRAP_SERVERS')
    topic_name = os.getenv('MSK_TOPIC_NAME', 'performance-test-data')
    
    if not bootstrap_servers:
        logger.error("MSK_BOOTSTRAP_SERVERS environment variable not set")
        exit(1)
    
    logger.info("Starting data producer", 
               test_run_id=test_run_id,
               total_documents=total_documents,
               fields_per_document=fields_per_document)
    
    producer = DataProducer(bootstrap_servers, topic_name)
    
    try:
        stats = await producer.produce_test_data(
            total_documents=total_documents,
            batch_size=batch_size,
            rate_limit=rate_limit
        )
        
        # Save production stats to S3
        import boto3
        s3_client = boto3.client('s3')
        bucket_name = os.getenv('RESULTS_BUCKET_NAME')
        
        if bucket_name:
            stats_key = f"raw-metrics/producer/{test_run_id}/production-stats.json"
            s3_client.put_object(
                Bucket=bucket_name,
                Key=stats_key,
                Body=json.dumps(stats, indent=2),
                ContentType='application/json'
            )
            logger.info("Production stats saved to S3", bucket=bucket_name, key=stats_key)
        
    except Exception as e:
        logger.error("Data producer failed", error=str(e))
        exit(1)


if __name__ == "__main__":
    asyncio.run(main())
