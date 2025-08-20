"""
Container orchestration and ECS task management.
"""

import asyncio
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
import boto3
import structlog

from ..config.settings import settings

logger = structlog.get_logger(__name__)


class ECSTaskManager:
    """Manages ECS task execution for performance testing."""
    
    def __init__(self):
        self.ecs_client = boto3.client('ecs', region_name=settings.aws.region)
        self.s3_client = boto3.client('s3', region_name=settings.aws.region)
        self.logs_client = boto3.client('logs', region_name=settings.aws.region)
    
    async def run_data_producer_task(self, 
                                   topic_name: str,
                                   message_count: int,
                                   messages_per_second: int) -> str:
        """
        Run data producer ECS task.
        
        Args:
            topic_name: Kafka topic name
            message_count: Total number of messages to produce
            messages_per_second: Rate limit for message production
            
        Returns:
            Task ARN
        """
        task_definition = f"{settings.aws.project_name}-data-producer"
        
        environment_variables = [
            {"name": "KAFKA_BOOTSTRAP_SERVERS", "value": settings.aws.msk_bootstrap_servers},
            {"name": "TOPIC_NAME", "value": topic_name},
            {"name": "MESSAGE_COUNT", "value": str(message_count)},
            {"name": "MESSAGES_PER_SECOND", "value": str(messages_per_second)},
            {"name": "S3_BUCKET", "value": settings.aws.s3_bucket_name}
        ]
        
        try:
            response = self.ecs_client.run_task(
                cluster=settings.ecs.cluster_name,
                taskDefinition=task_definition,
                launchType='FARGATE',
                networkConfiguration={
                    'awsvpcConfiguration': {
                        'subnets': [settings.aws.private_subnet_id],
                        'securityGroups': [settings.aws.ecs_security_group_id],
                        'assignPublicIp': 'DISABLED'
                    }
                },
                overrides={
                    'containerOverrides': [
                        {
                            'name': 'data-producer',
                            'environment': environment_variables
                        }
                    ]
                },
                capacityProviderStrategy=[
                    {
                        'capacityProvider': 'FARGATE_SPOT',
                        'weight': 1
                    }
                ],
                tags=[
                    {'key': 'Project', 'value': settings.aws.project_name},
                    {'key': 'Component', 'value': 'DataProducer'},
                    {'key': 'TestRun', 'value': datetime.utcnow().strftime('%Y%m%d_%H%M%S')}
                ]
            )
            
            task_arn = response['tasks'][0]['taskArn']
            logger.info("Started data producer task", task_arn=task_arn)
            
            return task_arn
            
        except Exception as e:
            logger.error("Failed to start data producer task", error=str(e))
            raise
    
    async def run_performance_test_task(self, 
                                      datastore_type: str,
                                      operation_type: str,
                                      test_config: Dict[str, Any]) -> str:
        """
        Run performance test ECS task.
        
        Args:
            datastore_type: Type of datastore to test
            operation_type: Type of operation to test
            test_config: Additional test configuration
            
        Returns:
            Task ARN
        """
        task_definition = f"{settings.aws.project_name}-performance-tester"
        
        environment_variables = [
            {"name": "DATASTORE_TYPE", "value": datastore_type},
            {"name": "OPERATION_TYPE", "value": operation_type},
            {"name": "TEST_CONFIG", "value": json.dumps(test_config)},
            {"name": "S3_BUCKET", "value": settings.aws.s3_bucket_name},
            {"name": "AWS_REGION", "value": settings.aws.region},
            {"name": "DOCUMENTDB_CONNECTION_STRING", "value": settings.aws.documentdb_connection_string},
            {"name": "DYNAMODB_TABLE_NAME", "value": settings.aws.dynamodb_table_name},
            {"name": "MONGODB_CONNECTION_STRING", "value": settings.third_party.mongodb_atlas_connection_string},
            {"name": "COUCHBASE_CONNECTION_STRING", "value": settings.third_party.couchbase_connection_string},
            {"name": "COUCHBASE_USERNAME", "value": settings.third_party.couchbase_username},
            {"name": "COUCHBASE_PASSWORD", "value": settings.third_party.couchbase_password}
        ]
        
        try:
            response = self.ecs_client.run_task(
                cluster=settings.ecs.cluster_name,
                taskDefinition=task_definition,
                launchType='FARGATE',
                networkConfiguration={
                    'awsvpcConfiguration': {
                        'subnets': [settings.aws.private_subnet_id],
                        'securityGroups': [settings.aws.ecs_security_group_id],
                        'assignPublicIp': 'DISABLED'
                    }
                },
                overrides={
                    'containerOverrides': [
                        {
                            'name': 'performance-tester',
                            'environment': environment_variables
                        }
                    ]
                },
                capacityProviderStrategy=[
                    {
                        'capacityProvider': 'FARGATE_SPOT',
                        'weight': 1
                    }
                ],
                tags=[
                    {'key': 'Project', 'value': settings.aws.project_name},
                    {'key': 'Component', 'value': 'PerformanceTester'},
                    {'key': 'Datastore', 'value': datastore_type},
                    {'key': 'Operation', 'value': operation_type},
                    {'key': 'TestRun', 'value': datetime.utcnow().strftime('%Y%m%d_%H%M%S')}
                ]
            )
            
            task_arn = response['tasks'][0]['taskArn']
            logger.info("Started performance test task", 
                       task_arn=task_arn,
                       datastore=datastore_type,
                       operation=operation_type)
            
            return task_arn
            
        except Exception as e:
            logger.error("Failed to start performance test task", 
                        datastore=datastore_type,
                        operation=operation_type,
                        error=str(e))
            raise
    
    async def run_results_aggregator_task(self, test_run_id: str) -> str:
        """
        Run results aggregator ECS task.
        
        Args:
            test_run_id: Unique identifier for the test run
            
        Returns:
            Task ARN
        """
        task_definition = f"{settings.aws.project_name}-results-aggregator"
        
        environment_variables = [
            {"name": "TEST_RUN_ID", "value": test_run_id},
            {"name": "S3_BUCKET", "value": settings.aws.s3_bucket_name},
            {"name": "AWS_REGION", "value": settings.aws.region}
        ]
        
        try:
            response = self.ecs_client.run_task(
                cluster=settings.ecs.cluster_name,
                taskDefinition=task_definition,
                launchType='FARGATE',
                networkConfiguration={
                    'awsvpcConfiguration': {
                        'subnets': [settings.aws.private_subnet_id],
                        'securityGroups': [settings.aws.ecs_security_group_id],
                        'assignPublicIp': 'DISABLED'
                    }
                },
                overrides={
                    'containerOverrides': [
                        {
                            'name': 'results-aggregator',
                            'environment': environment_variables
                        }
                    ]
                },
                capacityProviderStrategy=[
                    {
                        'capacityProvider': 'FARGATE',
                        'weight': 1
                    }
                ],
                tags=[
                    {'key': 'Project', 'value': settings.aws.project_name},
                    {'key': 'Component', 'value': 'ResultsAggregator'},
                    {'key': 'TestRun', 'value': test_run_id}
                ]
            )
            
            task_arn = response['tasks'][0]['taskArn']
            logger.info("Started results aggregator task", task_arn=task_arn, test_run_id=test_run_id)
            
            return task_arn
            
        except Exception as e:
            logger.error("Failed to start results aggregator task", 
                        test_run_id=test_run_id,
                        error=str(e))
            raise
    
    async def wait_for_task_completion(self, task_arn: str, timeout_seconds: int = 3600) -> Dict[str, Any]:
        """
        Wait for ECS task to complete.
        
        Args:
            task_arn: ARN of the task to monitor
            timeout_seconds: Maximum time to wait for completion
            
        Returns:
            Task completion status and details
        """
        start_time = datetime.utcnow()
        
        while True:
            try:
                response = self.ecs_client.describe_tasks(
                    cluster=settings.ecs.cluster_name,
                    tasks=[task_arn]
                )
                
                if not response['tasks']:
                    return {
                        "status": "ERROR",
                        "message": "Task not found"
                    }
                
                task = response['tasks'][0]
                last_status = task['lastStatus']
                
                if last_status == 'STOPPED':
                    stop_reason = task.get('stoppedReason', 'Unknown')
                    exit_code = None
                    
                    # Get exit code from containers
                    for container in task.get('containers', []):
                        if container.get('exitCode') is not None:
                            exit_code = container['exitCode']
                            break
                    
                    success = exit_code == 0 if exit_code is not None else False
                    
                    logger.info("Task completed", 
                               task_arn=task_arn,
                               status=last_status,
                               exit_code=exit_code,
                               stop_reason=stop_reason)
                    
                    return {
                        "status": "COMPLETED",
                        "success": success,
                        "exit_code": exit_code,
                        "stop_reason": stop_reason,
                        "task_details": task
                    }
                
                # Check timeout
                elapsed = (datetime.utcnow() - start_time).total_seconds()
                if elapsed > timeout_seconds:
                    logger.warning("Task timeout", task_arn=task_arn, elapsed_seconds=elapsed)
                    return {
                        "status": "TIMEOUT",
                        "message": f"Task did not complete within {timeout_seconds} seconds"
                    }
                
                # Wait before next check
                await asyncio.sleep(30)
                
            except Exception as e:
                logger.error("Error checking task status", task_arn=task_arn, error=str(e))
                return {
                    "status": "ERROR",
                    "message": str(e)
                }
    
    async def get_task_logs(self, task_arn: str, container_name: str) -> List[str]:
        """
        Get CloudWatch logs for a task container.
        
        Args:
            task_arn: ARN of the task
            container_name: Name of the container
            
        Returns:
            List of log messages
        """
        try:
            # Extract task ID from ARN
            task_id = task_arn.split('/')[-1]
            
            # Construct log group and stream names
            log_group = f"/ecs/{settings.aws.project_name}"
            log_stream = f"ecs/{container_name}/{task_id}"
            
            response = self.logs_client.get_log_events(
                logGroupName=log_group,
                logStreamName=log_stream,
                startFromHead=True
            )
            
            messages = [event['message'] for event in response.get('events', [])]
            logger.info("Retrieved task logs", task_arn=task_arn, message_count=len(messages))
            
            return messages
            
        except Exception as e:
            logger.warning("Failed to retrieve task logs", task_arn=task_arn, error=str(e))
            return []
    
    async def stop_task(self, task_arn: str, reason: str = "Manual stop") -> bool:
        """
        Stop a running ECS task.
        
        Args:
            task_arn: ARN of the task to stop
            reason: Reason for stopping the task
            
        Returns:
            True if task was stopped successfully
        """
        try:
            self.ecs_client.stop_task(
                cluster=settings.ecs.cluster_name,
                task=task_arn,
                reason=reason
            )
            
            logger.info("Stopped task", task_arn=task_arn, reason=reason)
            return True
            
        except Exception as e:
            logger.error("Failed to stop task", task_arn=task_arn, error=str(e))
            return False
    
    async def list_running_tasks(self, service_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        List currently running tasks in the cluster.
        
        Args:
            service_name: Optional service name to filter by
            
        Returns:
            List of task information
        """
        try:
            list_params = {
                'cluster': settings.ecs.cluster_name,
                'desiredStatus': 'RUNNING'
            }
            
            if service_name:
                list_params['serviceName'] = service_name
            
            response = self.ecs_client.list_tasks(**list_params)
            
            if not response['taskArns']:
                return []
            
            # Get detailed task information
            describe_response = self.ecs_client.describe_tasks(
                cluster=settings.ecs.cluster_name,
                tasks=response['taskArns']
            )
            
            tasks = []
            for task in describe_response['tasks']:
                task_info = {
                    'taskArn': task['taskArn'],
                    'taskDefinitionArn': task['taskDefinitionArn'],
                    'lastStatus': task['lastStatus'],
                    'desiredStatus': task['desiredStatus'],
                    'createdAt': task['createdAt'],
                    'startedAt': task.get('startedAt'),
                    'tags': {tag['key']: tag['value'] for tag in task.get('tags', [])}
                }
                tasks.append(task_info)
            
            logger.info("Listed running tasks", count=len(tasks))
            return tasks
            
        except Exception as e:
            logger.error("Failed to list running tasks", error=str(e))
            return []


class TestOrchestrator:
    """Orchestrates complete performance testing workflow."""
    
    def __init__(self):
        self.task_manager = ECSTaskManager()
        self.test_run_id = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
    
    async def run_complete_test_suite(self, 
                                    datastores: List[str],
                                    operations: List[str],
                                    produce_data: bool = True) -> Dict[str, Any]:
        """
        Run complete performance test suite.
        
        Args:
            datastores: List of datastore types to test
            operations: List of operation types to test
            produce_data: Whether to produce new data to Kafka
            
        Returns:
            Test execution summary
        """
        logger.info("Starting complete test suite", 
                   test_run_id=self.test_run_id,
                   datastores=datastores,
                   operations=operations)
        
        execution_summary = {
            "test_run_id": self.test_run_id,
            "start_time": datetime.utcnow().isoformat(),
            "datastores": datastores,
            "operations": operations,
            "tasks": [],
            "results": {}
        }
        
        try:
            # Step 1: Produce data to Kafka (if requested)
            if produce_data:
                logger.info("Producing test data to Kafka")
                producer_task_arn = await self.task_manager.run_data_producer_task(
                    topic_name="performance-test",
                    message_count=settings.test.producer_message_count,
                    messages_per_second=settings.test.producer_messages_per_second
                )
                
                execution_summary["tasks"].append({
                    "type": "data_producer",
                    "task_arn": producer_task_arn,
                    "status": "RUNNING"
                })
                
                # Wait for data production to complete
                producer_result = await self.task_manager.wait_for_task_completion(
                    producer_task_arn, 
                    timeout_seconds=1800  # 30 minutes
                )
                
                execution_summary["tasks"][-1]["status"] = producer_result["status"]
                execution_summary["tasks"][-1]["result"] = producer_result
                
                if not producer_result.get("success", False):
                    logger.error("Data producer failed", result=producer_result)
                    execution_summary["status"] = "FAILED"
                    execution_summary["error"] = "Data producer failed"
                    return execution_summary
            
            # Step 2: Run performance tests for each datastore and operation
            test_tasks = []
            
            for datastore in datastores:
                for operation in operations:
                    logger.info("Starting performance test", 
                               datastore=datastore, 
                               operation=operation)
                    
                    test_config = {
                        "document_count": settings.test.write_test_document_count,
                        "batch_size": settings.test.batch_size,
                        "concurrent_workers": settings.test.concurrent_workers,
                        "test_duration_seconds": 300
                    }
                    
                    task_arn = await self.task_manager.run_performance_test_task(
                        datastore_type=datastore,
                        operation_type=operation,
                        test_config=test_config
                    )
                    
                    test_tasks.append({
                        "datastore": datastore,
                        "operation": operation,
                        "task_arn": task_arn,
                        "start_time": datetime.utcnow().isoformat()
                    })
                    
                    execution_summary["tasks"].append({
                        "type": "performance_test",
                        "datastore": datastore,
                        "operation": operation,
                        "task_arn": task_arn,
                        "status": "RUNNING"
                    })
                    
                    # Brief delay between starting tasks
                    await asyncio.sleep(10)
            
            # Step 3: Wait for all performance tests to complete
            logger.info("Waiting for performance tests to complete", task_count=len(test_tasks))
            
            for i, test_task in enumerate(test_tasks):
                logger.info("Waiting for test completion", 
                           datastore=test_task["datastore"],
                           operation=test_task["operation"])
                
                result = await self.task_manager.wait_for_task_completion(
                    test_task["task_arn"],
                    timeout_seconds=1800  # 30 minutes per test
                )
                
                execution_summary["tasks"][i + (1 if produce_data else 0)]["status"] = result["status"]
                execution_summary["tasks"][i + (1 if produce_data else 0)]["result"] = result
                
                # Store individual test results
                test_key = f"{test_task['datastore']}_{test_task['operation']}"
                execution_summary["results"][test_key] = result
            
            # Step 4: Run results aggregator
            logger.info("Starting results aggregation")
            
            aggregator_task_arn = await self.task_manager.run_results_aggregator_task(
                test_run_id=self.test_run_id
            )
            
            execution_summary["tasks"].append({
                "type": "results_aggregator",
                "task_arn": aggregator_task_arn,
                "status": "RUNNING"
            })
            
            # Wait for aggregation to complete
            aggregator_result = await self.task_manager.wait_for_task_completion(
                aggregator_task_arn,
                timeout_seconds=600  # 10 minutes
            )
            
            execution_summary["tasks"][-1]["status"] = aggregator_result["status"]
            execution_summary["tasks"][-1]["result"] = aggregator_result
            
            # Final status
            execution_summary["end_time"] = datetime.utcnow().isoformat()
            execution_summary["status"] = "COMPLETED"
            
            # Count successful tests
            successful_tests = sum(1 for task in execution_summary["tasks"] 
                                 if task.get("result", {}).get("success", False))
            total_tests = len([task for task in execution_summary["tasks"] 
                             if task["type"] == "performance_test"])
            
            execution_summary["summary"] = {
                "total_tests": total_tests,
                "successful_tests": successful_tests,
                "success_rate": successful_tests / total_tests if total_tests > 0 else 0
            }
            
            logger.info("Test suite completed", 
                       test_run_id=self.test_run_id,
                       successful_tests=successful_tests,
                       total_tests=total_tests)
            
            return execution_summary
            
        except Exception as e:
            logger.error("Test suite failed", test_run_id=self.test_run_id, error=str(e))
            execution_summary["status"] = "FAILED"
            execution_summary["error"] = str(e)
            execution_summary["end_time"] = datetime.utcnow().isoformat()
            return execution_summary
    
    async def cleanup_test_resources(self) -> bool:
        """Clean up any running test tasks."""
        try:
            running_tasks = await self.task_manager.list_running_tasks()
            
            # Filter tasks related to this test run
            test_tasks = [
                task for task in running_tasks 
                if task.get('tags', {}).get('Project') == settings.aws.project_name
            ]
            
            logger.info("Cleaning up test resources", task_count=len(test_tasks))
            
            for task in test_tasks:
                await self.task_manager.stop_task(
                    task['taskArn'], 
                    reason="Test cleanup"
                )
            
            return True
            
        except Exception as e:
            logger.error("Failed to cleanup test resources", error=str(e))
            return False
