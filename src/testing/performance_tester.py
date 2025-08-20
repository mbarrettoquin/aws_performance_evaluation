"""
Performance testing framework for data stores.
"""

import asyncio
import time
import statistics
from typing import Dict, Any, List, Tuple, Optional
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import structlog

from .data_store_clients import DataStoreClient, DataStoreClientFactory
from ..data_generation.document_generator import DocumentGenerator
from ..config.settings import settings

logger = structlog.get_logger(__name__)


@dataclass
class TestMetrics:
    """Metrics collected during performance tests."""
    operation_type: str
    datastore_type: str
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    total_operations: int
    successful_operations: int
    failed_operations: int
    operations_per_second: float
    average_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    min_latency_ms: float
    max_latency_ms: float
    error_rate: float
    throughput_mbps: Optional[float] = None
    memory_usage_mb: Optional[float] = None


@dataclass
class TestConfiguration:
    """Configuration for performance tests."""
    datastore_type: str
    operation_type: str
    document_count: int
    batch_size: int
    concurrent_workers: int
    test_duration_seconds: int
    ramp_up_duration_seconds: int = 30
    cool_down_duration_seconds: int = 30


class PerformanceTester:
    """Main performance testing orchestrator."""
    
    def __init__(self, test_config: TestConfiguration):
        self.config = test_config
        self.client: Optional[DataStoreClient] = None
        self.document_generator = DocumentGenerator()
        self.test_data: List[Dict[str, Any]] = []
        self.latency_measurements: List[float] = []
    
    async def setup(self) -> bool:
        """Set up the performance test environment."""
        try:
            # Create data store client
            self.client = DataStoreClientFactory.create_client(self.config.datastore_type)
            
            # Connect to data store
            if not await self.client.connect():
                logger.error("Failed to connect to data store", datastore=self.config.datastore_type)
                return False
            
            # Pre-generate test data
            logger.info("Generating test data", document_count=self.config.document_count)
            self.test_data = self.document_generator.generate_batch(self.config.document_count)
            
            logger.info("Performance test setup complete", 
                       datastore=self.config.datastore_type,
                       operation=self.config.operation_type,
                       documents=len(self.test_data))
            return True
            
        except Exception as e:
            logger.error("Failed to setup performance test", error=str(e))
            return False
    
    async def teardown(self) -> None:
        """Clean up test environment."""
        if self.client:
            await self.client.disconnect()
        logger.info("Performance test teardown complete")
    
    async def run_test(self) -> TestMetrics:
        """
        Run the complete performance test.
        
        Returns:
            TestMetrics with detailed performance measurements
        """
        start_time = datetime.utcnow()
        
        try:
            # Run the specific test based on operation type
            if self.config.operation_type == "write":
                metrics = await self._run_write_test()
            elif self.config.operation_type == "read_by_id":
                metrics = await self._run_read_by_id_test()
            elif self.config.operation_type == "query":
                metrics = await self._run_query_test()
            elif self.config.operation_type == "mixed_workload":
                metrics = await self._run_mixed_workload_test()
            else:
                raise ValueError(f"Unsupported operation type: {self.config.operation_type}")
            
            metrics.start_time = start_time
            metrics.end_time = datetime.utcnow()
            
            logger.info("Performance test completed", 
                       datastore=self.config.datastore_type,
                       operation=self.config.operation_type,
                       ops_per_second=metrics.operations_per_second,
                       error_rate=metrics.error_rate)
            
            return metrics
            
        except Exception as e:
            logger.error("Performance test failed", error=str(e))
            # Return error metrics
            return TestMetrics(
                operation_type=self.config.operation_type,
                datastore_type=self.config.datastore_type,
                start_time=start_time,
                end_time=datetime.utcnow(),
                duration_seconds=0,
                total_operations=0,
                successful_operations=0,
                failed_operations=1,
                operations_per_second=0,
                average_latency_ms=0,
                p95_latency_ms=0,
                p99_latency_ms=0,
                min_latency_ms=0,
                max_latency_ms=0,
                error_rate=1.0
            )
    
    async def _run_write_test(self) -> TestMetrics:
        """Run write performance test."""
        logger.info("Starting write performance test")
        
        start_time = time.time()
        self.latency_measurements = []
        successful_ops = 0
        failed_ops = 0
        
        # Create worker tasks
        tasks = []
        documents_per_worker = len(self.test_data) // self.config.concurrent_workers
        
        for worker_id in range(self.config.concurrent_workers):
            start_idx = worker_id * documents_per_worker
            end_idx = start_idx + documents_per_worker
            if worker_id == self.config.concurrent_workers - 1:
                end_idx = len(self.test_data)  # Last worker gets remaining documents
            
            worker_data = self.test_data[start_idx:end_idx]
            task = asyncio.create_task(
                self._write_worker(worker_id, worker_data)
            )
            tasks.append(task)
        
        # Wait for all workers to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Aggregate results
        for result in results:
            if isinstance(result, Exception):
                logger.error("Worker failed", error=str(result))
                failed_ops += 1
            else:
                success, failed = result
                successful_ops += success
                failed_ops += failed
        
        end_time = time.time()
        duration = end_time - start_time
        
        return self._calculate_metrics(
            operation_type="write",
            duration=duration,
            successful_ops=successful_ops,
            failed_ops=failed_ops
        )
    
    async def _write_worker(self, worker_id: int, documents: List[Dict[str, Any]]) -> Tuple[int, int]:
        """Worker task for write operations."""
        successful = 0
        failed = 0
        
        # Process documents in batches
        for i in range(0, len(documents), self.config.batch_size):
            batch = documents[i:i + self.config.batch_size]
            
            latency_start = time.time()
            success_count, failure_count = await self.client.write_batch(batch)
            latency = (time.time() - latency_start) * 1000  # Convert to ms
            
            # Record latency per document in batch
            if success_count > 0:
                avg_latency_per_doc = latency / len(batch)
                self.latency_measurements.extend([avg_latency_per_doc] * success_count)
            
            successful += success_count
            failed += failure_count
            
            # Small delay to prevent overwhelming the data store
            await asyncio.sleep(0.001)
        
        logger.debug("Write worker completed", 
                    worker_id=worker_id, 
                    successful=successful, 
                    failed=failed)
        
        return successful, failed
    
    async def _run_read_by_id_test(self) -> TestMetrics:
        """Run read-by-ID performance test."""
        logger.info("Starting read-by-ID performance test")
        
        # First ensure we have data to read (write some documents)
        if not await self._ensure_test_data_exists():
            raise RuntimeError("Failed to ensure test data exists for read test")
        
        start_time = time.time()
        self.latency_measurements = []
        successful_ops = 0
        failed_ops = 0
        
        # Get document IDs to read
        document_ids = [doc['document_id'] for doc in self.test_data[:self.config.document_count]]
        
        # Create worker tasks
        tasks = []
        ids_per_worker = len(document_ids) // self.config.concurrent_workers
        
        for worker_id in range(self.config.concurrent_workers):
            start_idx = worker_id * ids_per_worker
            end_idx = start_idx + ids_per_worker
            if worker_id == self.config.concurrent_workers - 1:
                end_idx = len(document_ids)
            
            worker_ids = document_ids[start_idx:end_idx]
            task = asyncio.create_task(
                self._read_worker(worker_id, worker_ids)
            )
            tasks.append(task)
        
        # Wait for all workers to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Aggregate results
        for result in results:
            if isinstance(result, Exception):
                logger.error("Read worker failed", error=str(result))
                failed_ops += 1
            else:
                success, failed = result
                successful_ops += success
                failed_ops += failed
        
        end_time = time.time()
        duration = end_time - start_time
        
        return self._calculate_metrics(
            operation_type="read_by_id",
            duration=duration,
            successful_ops=successful_ops,
            failed_ops=failed_ops
        )
    
    async def _read_worker(self, worker_id: int, document_ids: List[str]) -> Tuple[int, int]:
        """Worker task for read operations."""
        successful = 0
        failed = 0
        
        for doc_id in document_ids:
            latency_start = time.time()
            document = await self.client.read_by_id(doc_id)
            latency = (time.time() - latency_start) * 1000
            
            self.latency_measurements.append(latency)
            
            if document:
                successful += 1
            else:
                failed += 1
            
            # Small delay
            await asyncio.sleep(0.001)
        
        logger.debug("Read worker completed", 
                    worker_id=worker_id, 
                    successful=successful, 
                    failed=failed)
        
        return successful, failed
    
    async def _run_query_test(self) -> TestMetrics:
        """Run query performance test."""
        logger.info("Starting query performance test")
        
        # Ensure test data exists
        if not await self._ensure_test_data_exists():
            raise RuntimeError("Failed to ensure test data exists for query test")
        
        start_time = time.time()
        self.latency_measurements = []
        successful_ops = 0
        failed_ops = 0
        
        # Generate different query patterns
        query_patterns = self.document_generator.get_sample_queries()
        
        # Run queries repeatedly
        target_operations = self.config.document_count
        operations_per_query = target_operations // len(query_patterns)
        
        for query in query_patterns:
            for _ in range(operations_per_query):
                latency_start = time.time()
                results = await self.client.query_documents(query, limit=100)
                latency = (time.time() - latency_start) * 1000
                
                self.latency_measurements.append(latency)
                
                if results is not None:
                    successful_ops += 1
                else:
                    failed_ops += 1
                
                await asyncio.sleep(0.01)  # Slightly longer delay for queries
        
        end_time = time.time()
        duration = end_time - start_time
        
        return self._calculate_metrics(
            operation_type="query",
            duration=duration,
            successful_ops=successful_ops,
            failed_ops=failed_ops
        )
    
    async def _run_mixed_workload_test(self) -> TestMetrics:
        """Run mixed workload test (read/write/query)."""
        logger.info("Starting mixed workload performance test")
        
        # Ensure some base data exists
        if not await self._ensure_test_data_exists():
            raise RuntimeError("Failed to ensure test data exists for mixed workload test")
        
        start_time = time.time()
        self.latency_measurements = []
        successful_ops = 0
        failed_ops = 0
        
        # Define workload mix (40% read, 40% write, 20% query)
        total_ops = self.config.document_count
        write_ops = int(total_ops * 0.4)
        read_ops = int(total_ops * 0.4)
        query_ops = total_ops - write_ops - read_ops
        
        # Create mixed operation list
        operations = ['write'] * write_ops + ['read'] * read_ops + ['query'] * query_ops
        
        # Shuffle operations for realistic mixed workload
        import random
        random.shuffle(operations)
        
        # Execute mixed operations
        document_ids = [doc['document_id'] for doc in self.test_data]
        query_patterns = self.document_generator.get_sample_queries()
        
        for i, operation in enumerate(operations):
            try:
                latency_start = time.time()
                
                if operation == 'write':
                    # Write a new document
                    doc_index = i % len(self.test_data)
                    success = await self.client.write_document(self.test_data[doc_index])
                    
                elif operation == 'read':
                    # Read an existing document
                    doc_id = document_ids[i % len(document_ids)]
                    result = await self.client.read_by_id(doc_id)
                    success = result is not None
                    
                elif operation == 'query':
                    # Execute a query
                    query = query_patterns[i % len(query_patterns)]
                    result = await self.client.query_documents(query, limit=50)
                    success = result is not None
                
                latency = (time.time() - latency_start) * 1000
                self.latency_measurements.append(latency)
                
                if success:
                    successful_ops += 1
                else:
                    failed_ops += 1
                    
            except Exception as e:
                logger.warning("Mixed workload operation failed", operation=operation, error=str(e))
                failed_ops += 1
            
            # Brief delay between operations
            await asyncio.sleep(0.001)
        
        end_time = time.time()
        duration = end_time - start_time
        
        return self._calculate_metrics(
            operation_type="mixed_workload",
            duration=duration,
            successful_ops=successful_ops,
            failed_ops=failed_ops
        )
    
    async def _ensure_test_data_exists(self) -> bool:
        """Ensure test data exists in the data store for read/query tests."""
        try:
            # Check if data already exists by trying to read a sample document
            sample_id = self.test_data[0]['document_id']
            existing_doc = await self.client.read_by_id(sample_id)
            
            if existing_doc:
                logger.info("Test data already exists")
                return True
            
            # Data doesn't exist, write it
            logger.info("Writing test data for read/query tests")
            success_count, failure_count = await self.client.write_batch(self.test_data)
            
            if success_count > 0:
                logger.info("Test data written successfully", 
                           successful=success_count, 
                           failed=failure_count)
                # Wait a moment for data to be available
                await asyncio.sleep(2)
                return True
            else:
                logger.error("Failed to write test data")
                return False
                
        except Exception as e:
            logger.error("Failed to ensure test data exists", error=str(e))
            return False
    
    def _calculate_metrics(self, operation_type: str, duration: float, 
                          successful_ops: int, failed_ops: int) -> TestMetrics:
        """Calculate performance metrics from test results."""
        total_ops = successful_ops + failed_ops
        ops_per_second = successful_ops / duration if duration > 0 else 0
        error_rate = failed_ops / total_ops if total_ops > 0 else 0
        
        # Calculate latency statistics
        if self.latency_measurements:
            avg_latency = statistics.mean(self.latency_measurements)
            min_latency = min(self.latency_measurements)
            max_latency = max(self.latency_measurements)
            
            # Calculate percentiles
            sorted_latencies = sorted(self.latency_measurements)
            p95_index = int(len(sorted_latencies) * 0.95)
            p99_index = int(len(sorted_latencies) * 0.99)
            p95_latency = sorted_latencies[p95_index] if p95_index < len(sorted_latencies) else max_latency
            p99_latency = sorted_latencies[p99_index] if p99_index < len(sorted_latencies) else max_latency
        else:
            avg_latency = p95_latency = p99_latency = min_latency = max_latency = 0
        
        return TestMetrics(
            operation_type=operation_type,
            datastore_type=self.config.datastore_type,
            start_time=datetime.utcnow(),  # Will be overridden by caller
            end_time=datetime.utcnow(),    # Will be overridden by caller
            duration_seconds=duration,
            total_operations=total_ops,
            successful_operations=successful_ops,
            failed_operations=failed_ops,
            operations_per_second=ops_per_second,
            average_latency_ms=avg_latency,
            p95_latency_ms=p95_latency,
            p99_latency_ms=p99_latency,
            min_latency_ms=min_latency,
            max_latency_ms=max_latency,
            error_rate=error_rate
        )


class TestSuite:
    """Orchestrates multiple performance tests."""
    
    def __init__(self, datastore_types: List[str]):
        self.datastore_types = datastore_types
        self.test_results: List[TestMetrics] = []
    
    async def run_comprehensive_tests(self) -> List[TestMetrics]:
        """
        Run comprehensive performance tests across all data stores.
        
        Returns:
            List of TestMetrics for all completed tests
        """
        test_configurations = [
            # Write performance tests
            TestConfiguration(
                datastore_type="",  # Will be set per datastore
                operation_type="write",
                document_count=settings.test.write_test_document_count,
                batch_size=settings.test.batch_size,
                concurrent_workers=settings.test.concurrent_workers,
                test_duration_seconds=300  # 5 minutes
            ),
            # Read performance tests
            TestConfiguration(
                datastore_type="",
                operation_type="read_by_id",
                document_count=settings.test.read_test_document_count,
                batch_size=1,  # Individual reads
                concurrent_workers=settings.test.concurrent_workers,
                test_duration_seconds=300
            ),
            # Query performance tests
            TestConfiguration(
                datastore_type="",
                operation_type="query",
                document_count=500,  # Number of queries to execute
                batch_size=1,
                concurrent_workers=4,  # Fewer workers for complex queries
                test_duration_seconds=300
            ),
            # Mixed workload tests
            TestConfiguration(
                datastore_type="",
                operation_type="mixed_workload",
                document_count=settings.test.mixed_workload_operations,
                batch_size=settings.test.batch_size,
                concurrent_workers=settings.test.concurrent_workers,
                test_duration_seconds=600  # 10 minutes for mixed workload
            )
        ]
        
        results = []
        
        for datastore_type in self.datastore_types:
            logger.info("Starting tests for datastore", datastore=datastore_type)
            
            for test_config in test_configurations:
                test_config.datastore_type = datastore_type
                
                logger.info("Running test", 
                           datastore=datastore_type, 
                           operation=test_config.operation_type)
                
                tester = PerformanceTester(test_config)
                
                try:
                    if await tester.setup():
                        metrics = await tester.run_test()
                        results.append(metrics)
                        
                        logger.info("Test completed successfully",
                                   datastore=datastore_type,
                                   operation=test_config.operation_type,
                                   ops_per_second=metrics.operations_per_second)
                    else:
                        logger.error("Failed to setup test", 
                                   datastore=datastore_type,
                                   operation=test_config.operation_type)
                        
                except Exception as e:
                    logger.error("Test failed", 
                               datastore=datastore_type,
                               operation=test_config.operation_type,
                               error=str(e))
                finally:
                    await tester.teardown()
                
                # Brief pause between tests
                await asyncio.sleep(30)
        
        self.test_results = results
        return results
    
    def get_results_summary(self) -> Dict[str, Any]:
        """Get summary of all test results."""
        if not self.test_results:
            return {}
        
        summary = {
            "test_count": len(self.test_results),
            "datastores_tested": list(set(result.datastore_type for result in self.test_results)),
            "operations_tested": list(set(result.operation_type for result in self.test_results)),
            "total_duration_seconds": sum(result.duration_seconds for result in self.test_results),
            "total_operations": sum(result.total_operations for result in self.test_results),
            "overall_success_rate": (
                sum(result.successful_operations for result in self.test_results) /
                sum(result.total_operations for result in self.test_results)
                if sum(result.total_operations for result in self.test_results) > 0 else 0
            )
        }
        
        return summary
