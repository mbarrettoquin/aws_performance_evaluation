"""
Data store client implementations for performance testing.
"""

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Tuple
import structlog

# Data store specific imports
import boto3
from pymongo import MongoClient
from motor.motor_asyncio import AsyncIOMotorClient
from couchbase.cluster import Cluster
from couchbase.auth import PasswordAuthenticator
from couchbase.options import ClusterOptions

from ..config.settings import settings

logger = structlog.get_logger(__name__)


class DataStoreClient(ABC):
    """Abstract base class for data store clients."""
    
    @abstractmethod
    async def connect(self) -> bool:
        """Establish connection to data store."""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection to data store."""
        pass
    
    @abstractmethod
    async def write_document(self, document: Dict[str, Any]) -> bool:
        """Write a single document."""
        pass
    
    @abstractmethod
    async def write_batch(self, documents: List[Dict[str, Any]]) -> Tuple[int, int]:
        """Write a batch of documents. Returns (success_count, failure_count)."""
        pass
    
    @abstractmethod
    async def read_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Read document by ID."""
        pass
    
    @abstractmethod
    async def query_documents(self, query: Dict[str, Any], limit: int = 100) -> List[Dict[str, Any]]:
        """Query documents by criteria."""
        pass
    
    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """Get data store statistics."""
        pass


class DocumentDBClient(DataStoreClient):
    """DocumentDB client implementation."""
    
    def __init__(self, connection_string: str, database_name: str = "performance_test"):
        self.connection_string = connection_string
        self.database_name = database_name
        self.collection_name = "test_documents"
        self.client: Optional[AsyncIOMotorClient] = None
        self.collection = None
    
    async def connect(self) -> bool:
        """Connect to DocumentDB."""
        try:
            self.client = AsyncIOMotorClient(self.connection_string)
            # Test connection
            await self.client.admin.command('ping')
            
            self.collection = self.client[self.database_name][self.collection_name]
            
            # Create indexes for query performance
            await self.collection.create_index("document_id", unique=True)
            await self.collection.create_index("timestamp")
            await self.collection.create_index([("category", 1), ("status", 1)])
            
            logger.info("Connected to DocumentDB", database=self.database_name)
            return True
            
        except Exception as e:
            logger.error("Failed to connect to DocumentDB", error=str(e))
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from DocumentDB."""
        if self.client:
            self.client.close()
            logger.info("Disconnected from DocumentDB")
    
    async def write_document(self, document: Dict[str, Any]) -> bool:
        """Write a single document to DocumentDB."""
        try:
            await self.collection.insert_one(document)
            return True
        except Exception as e:
            logger.warning("Failed to write document", document_id=document.get('document_id'), error=str(e))
            return False
    
    async def write_batch(self, documents: List[Dict[str, Any]]) -> Tuple[int, int]:
        """Write batch of documents to DocumentDB."""
        try:
            result = await self.collection.insert_many(documents, ordered=False)
            success_count = len(result.inserted_ids)
            failure_count = len(documents) - success_count
            return success_count, failure_count
            
        except Exception as e:
            logger.warning("Batch write failed", batch_size=len(documents), error=str(e))
            return 0, len(documents)
    
    async def read_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Read document by ID from DocumentDB."""
        try:
            document = await self.collection.find_one({"document_id": document_id})
            if document:
                document.pop('_id', None)  # Remove MongoDB ObjectId
            return document
        except Exception as e:
            logger.warning("Failed to read document", document_id=document_id, error=str(e))
            return None
    
    async def query_documents(self, query: Dict[str, Any], limit: int = 100) -> List[Dict[str, Any]]:
        """Query documents from DocumentDB."""
        try:
            cursor = self.collection.find(query).limit(limit)
            documents = await cursor.to_list(length=limit)
            # Remove MongoDB ObjectIds
            for doc in documents:
                doc.pop('_id', None)
            return documents
        except Exception as e:
            logger.warning("Query failed", query=query, error=str(e))
            return []
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get DocumentDB collection statistics."""
        try:
            stats = await self.client[self.database_name].command("collStats", self.collection_name)
            return {
                "document_count": stats.get("count", 0),
                "storage_size_bytes": stats.get("storageSize", 0),
                "index_count": stats.get("nindexes", 0),
                "avg_document_size": stats.get("avgObjSize", 0)
            }
        except Exception as e:
            logger.warning("Failed to get stats", error=str(e))
            return {}


class DynamoDBClient(DataStoreClient):
    """DynamoDB client implementation."""
    
    def __init__(self, table_name: str, region_name: str):
        self.table_name = table_name
        self.region_name = region_name
        self.dynamodb = None
        self.table = None
    
    async def connect(self) -> bool:
        """Connect to DynamoDB."""
        try:
            self.dynamodb = boto3.resource('dynamodb', region_name=self.region_name)
            self.table = self.dynamodb.Table(self.table_name)
            
            # Test connection
            response = self.table.describe()
            logger.info("Connected to DynamoDB", table=self.table_name, status=response['Table']['TableStatus'])
            return True
            
        except Exception as e:
            logger.error("Failed to connect to DynamoDB", error=str(e))
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from DynamoDB."""
        # DynamoDB doesn't require explicit disconnection
        logger.info("Disconnected from DynamoDB")
    
    async def write_document(self, document: Dict[str, Any]) -> bool:
        """Write document to DynamoDB."""
        try:
            # Convert datetime strings to ISO format for DynamoDB
            processed_doc = self._process_document_for_dynamodb(document)
            self.table.put_item(Item=processed_doc)
            return True
        except Exception as e:
            logger.warning("Failed to write document", document_id=document.get('document_id'), error=str(e))
            return False
    
    async def write_batch(self, documents: List[Dict[str, Any]]) -> Tuple[int, int]:
        """Write batch to DynamoDB."""
        success_count = 0
        failure_count = 0
        
        # DynamoDB batch_writer handles chunking automatically
        with self.table.batch_writer() as batch:
            for doc in documents:
                try:
                    processed_doc = self._process_document_for_dynamodb(doc)
                    batch.put_item(Item=processed_doc)
                    success_count += 1
                except Exception as e:
                    logger.warning("Failed to write document in batch", 
                                  document_id=doc.get('document_id'), error=str(e))
                    failure_count += 1
        
        return success_count, failure_count
    
    async def read_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Read document by ID from DynamoDB."""
        try:
            response = self.table.get_item(Key={'document_id': document_id})
            return response.get('Item')
        except Exception as e:
            logger.warning("Failed to read document", document_id=document_id, error=str(e))
            return None
    
    async def query_documents(self, query: Dict[str, Any], limit: int = 100) -> List[Dict[str, Any]]:
        """Query documents from DynamoDB using GSI."""
        try:
            # Simple query implementation - would need enhancement for complex queries
            if 'category' in query and 'status' in query:
                response = self.table.query(
                    IndexName='category-status-index',
                    KeyConditionExpression='category = :cat AND #status = :stat',
                    ExpressionAttributeNames={'#status': 'status'},
                    ExpressionAttributeValues={
                        ':cat': query['category'],
                        ':stat': query['status']
                    },
                    Limit=limit
                )
                return response.get('Items', [])
            else:
                # Fall back to scan for other queries (less efficient)
                response = self.table.scan(Limit=limit)
                return response.get('Items', [])
                
        except Exception as e:
            logger.warning("Query failed", query=query, error=str(e))
            return []
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get DynamoDB table statistics."""
        try:
            response = self.table.describe()
            table_info = response['Table']
            return {
                "document_count": table_info.get('ItemCount', 0),
                "table_size_bytes": table_info.get('TableSizeBytes', 0),
                "table_status": table_info.get('TableStatus', 'UNKNOWN'),
                "read_capacity": table_info.get('BillingModeSummary', {}).get('BillingMode', 'ON_DEMAND')
            }
        except Exception as e:
            logger.warning("Failed to get stats", error=str(e))
            return {}
    
    def _process_document_for_dynamodb(self, document: Dict[str, Any]) -> Dict[str, Any]:
        """Process document for DynamoDB compatibility."""
        # DynamoDB has some type restrictions, handle them here
        processed = {}
        for key, value in document.items():
            if value is None:
                continue  # Skip None values
            elif isinstance(value, (list, dict)):
                processed[key] = value  # DynamoDB handles these natively
            else:
                processed[key] = value
        return processed


class MongoDBAtlasClient(DataStoreClient):
    """MongoDB Atlas client implementation."""
    
    def __init__(self, connection_string: str, database_name: str = "performance_test"):
        self.connection_string = connection_string
        self.database_name = database_name
        self.collection_name = "test_documents"
        self.client: Optional[AsyncIOMotorClient] = None
        self.collection = None
    
    async def connect(self) -> bool:
        """Connect to MongoDB Atlas."""
        try:
            self.client = AsyncIOMotorClient(self.connection_string)
            # Test connection
            await self.client.admin.command('ping')
            
            self.collection = self.client[self.database_name][self.collection_name]
            
            # Create indexes
            await self.collection.create_index("document_id", unique=True)
            await self.collection.create_index("timestamp")
            await self.collection.create_index([("category", 1), ("status", 1)])
            
            logger.info("Connected to MongoDB Atlas", database=self.database_name)
            return True
            
        except Exception as e:
            logger.error("Failed to connect to MongoDB Atlas", error=str(e))
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from MongoDB Atlas."""
        if self.client:
            self.client.close()
            logger.info("Disconnected from MongoDB Atlas")
    
    async def write_document(self, document: Dict[str, Any]) -> bool:
        """Write document to MongoDB Atlas."""
        try:
            await self.collection.insert_one(document)
            return True
        except Exception as e:
            logger.warning("Failed to write document", document_id=document.get('document_id'), error=str(e))
            return False
    
    async def write_batch(self, documents: List[Dict[str, Any]]) -> Tuple[int, int]:
        """Write batch to MongoDB Atlas."""
        try:
            result = await self.collection.insert_many(documents, ordered=False)
            success_count = len(result.inserted_ids)
            failure_count = len(documents) - success_count
            return success_count, failure_count
        except Exception as e:
            logger.warning("Batch write failed", batch_size=len(documents), error=str(e))
            return 0, len(documents)
    
    async def read_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Read document by ID from MongoDB Atlas."""
        try:
            document = await self.collection.find_one({"document_id": document_id})
            if document:
                document.pop('_id', None)
            return document
        except Exception as e:
            logger.warning("Failed to read document", document_id=document_id, error=str(e))
            return None
    
    async def query_documents(self, query: Dict[str, Any], limit: int = 100) -> List[Dict[str, Any]]:
        """Query documents from MongoDB Atlas."""
        try:
            cursor = self.collection.find(query).limit(limit)
            documents = await cursor.to_list(length=limit)
            for doc in documents:
                doc.pop('_id', None)
            return documents
        except Exception as e:
            logger.warning("Query failed", query=query, error=str(e))
            return []
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get MongoDB Atlas collection statistics."""
        try:
            stats = await self.client[self.database_name].command("collStats", self.collection_name)
            return {
                "document_count": stats.get("count", 0),
                "storage_size_bytes": stats.get("storageSize", 0),
                "index_count": stats.get("nindexes", 0),
                "avg_document_size": stats.get("avgObjSize", 0)
            }
        except Exception as e:
            logger.warning("Failed to get stats", error=str(e))
            return {}


class CouchbaseCapellaClient(DataStoreClient):
    """Couchbase Capella client implementation."""
    
    def __init__(self, connection_string: str, username: str, password: str, bucket_name: str):
        self.connection_string = connection_string
        self.username = username
        self.password = password
        self.bucket_name = bucket_name
        self.cluster = None
        self.bucket = None
        self.collection = None
    
    async def connect(self) -> bool:
        """Connect to Couchbase Capella."""
        try:
            auth = PasswordAuthenticator(self.username, self.password)
            self.cluster = Cluster(self.connection_string, ClusterOptions(auth))
            
            # Wait for connection
            await asyncio.sleep(2)
            
            self.bucket = self.cluster.bucket(self.bucket_name)
            self.collection = self.bucket.default_collection()
            
            logger.info("Connected to Couchbase Capella", bucket=self.bucket_name)
            return True
            
        except Exception as e:
            logger.error("Failed to connect to Couchbase Capella", error=str(e))
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from Couchbase Capella."""
        # Couchbase Python SDK doesn't require explicit disconnect
        logger.info("Disconnected from Couchbase Capella")
    
    async def write_document(self, document: Dict[str, Any]) -> bool:
        """Write document to Couchbase Capella."""
        try:
            document_id = document.get('document_id')
            self.collection.upsert(document_id, document)
            return True
        except Exception as e:
            logger.warning("Failed to write document", document_id=document.get('document_id'), error=str(e))
            return False
    
    async def write_batch(self, documents: List[Dict[str, Any]]) -> Tuple[int, int]:
        """Write batch to Couchbase Capella."""
        success_count = 0
        failure_count = 0
        
        for doc in documents:
            if await self.write_document(doc):
                success_count += 1
            else:
                failure_count += 1
        
        return success_count, failure_count
    
    async def read_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        """Read document by ID from Couchbase Capella."""
        try:
            result = self.collection.get(document_id)
            return result.content_as[dict]
        except Exception as e:
            logger.warning("Failed to read document", document_id=document_id, error=str(e))
            return None
    
    async def query_documents(self, query: Dict[str, Any], limit: int = 100) -> List[Dict[str, Any]]:
        """Query documents from Couchbase Capella using N1QL."""
        try:
            # Build N1QL query
            where_clauses = []
            for key, value in query.items():
                if isinstance(value, str):
                    where_clauses.append(f"`{key}` = '{value}'")
                else:
                    where_clauses.append(f"`{key}` = {value}")
            
            where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
            n1ql_query = f"SELECT META().id, * FROM `{self.bucket_name}` WHERE {where_clause} LIMIT {limit}"
            
            result = self.cluster.query(n1ql_query)
            documents = []
            for row in result:
                documents.append(row)
            
            return documents
            
        except Exception as e:
            logger.warning("Query failed", query=query, error=str(e))
            return []
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get Couchbase Capella bucket statistics."""
        try:
            # Couchbase stats would require admin API access
            # For now, return basic info
            return {
                "bucket_name": self.bucket_name,
                "connection_status": "connected"
            }
        except Exception as e:
            logger.warning("Failed to get stats", error=str(e))
            return {}


class DataStoreClientFactory:
    """Factory for creating data store clients."""
    
    @staticmethod
    def create_client(datastore_type: str) -> DataStoreClient:
        """
        Create appropriate client for data store type.
        
        Args:
            datastore_type: Type of data store (documentdb, dynamodb, mongodb, couchbase)
            
        Returns:
            DataStoreClient instance
        """
        if datastore_type == "documentdb":
            return DocumentDBClient(
                connection_string=settings.aws.documentdb_connection_string,
                database_name="performance_test"
            )
        elif datastore_type == "dynamodb":
            return DynamoDBClient(
                table_name=settings.aws.dynamodb_table_name,
                region_name=settings.aws.region
            )
        elif datastore_type == "mongodb":
            return MongoDBAtlasClient(
                connection_string=settings.third_party.mongodb_atlas_connection_string,
                database_name=settings.third_party.mongodb_database_name
            )
        elif datastore_type == "couchbase":
            return CouchbaseCapellaClient(
                connection_string=settings.third_party.couchbase_connection_string,
                username=settings.third_party.couchbase_username,
                password=settings.third_party.couchbase_password,
                bucket_name=settings.third_party.couchbase_bucket_name
            )
        else:
            raise ValueError(f"Unsupported datastore type: {datastore_type}")
