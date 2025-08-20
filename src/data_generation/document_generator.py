"""
Document generator for creating realistic test data.
"""

import json
import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List
from faker import Faker
import structlog

logger = structlog.get_logger(__name__)


class DocumentGenerator:
    """Generates realistic documents for performance testing."""
    
    def __init__(self, fields_per_document: int = 300):
        """
        Initialize document generator.
        
        Args:
            fields_per_document: Number of fields to include in each document
        """
        self.fields_per_document = fields_per_document
        self.fake = Faker()
        
        # Pre-generate some values for better performance
        self.categories = ['electronics', 'clothing', 'books', 'sports', 'home', 'automotive']
        self.statuses = ['active', 'inactive', 'pending', 'archived']
        self.regions = ['us-east-1', 'us-west-2', 'eu-west-1', 'ap-southeast-1']
        
        logger.info("DocumentGenerator initialized", fields_per_document=fields_per_document)
    
    def generate_document(self, document_id: str = None) -> Dict[str, Any]:
        """
        Generate a single document with realistic field distribution.
        
        Args:
            document_id: Optional document ID, generates UUID if not provided
            
        Returns:
            Dictionary representing a document
        """
        if document_id is None:
            document_id = str(uuid.uuid4())
        
        base_timestamp = datetime.utcnow()
        
        # Core required fields for queries
        document = {
            'document_id': document_id,
            'timestamp': base_timestamp.isoformat(),
            'category': random.choice(self.categories),
            'status': random.choice(self.statuses),
            'region': random.choice(self.regions),
            'created_at': base_timestamp.isoformat(),
            'updated_at': (base_timestamp + timedelta(seconds=random.randint(0, 3600))).isoformat(),
        }
        
        # Calculate remaining fields to generate
        remaining_fields = self.fields_per_document - len(document)
        
        # Generate additional fields with varied types
        for i in range(remaining_fields):
            field_name = f"field_{i:03d}"
            field_type = random.choice(['string', 'number', 'boolean', 'array', 'object'])
            
            if field_type == 'string':
                document[field_name] = self.fake.text(max_nb_chars=50)
            elif field_type == 'number':
                if random.choice([True, False]):
                    document[field_name] = random.randint(1, 10000)
                else:
                    document[field_name] = round(random.uniform(0.1, 1000.0), 2)
            elif field_type == 'boolean':
                document[field_name] = random.choice([True, False])
            elif field_type == 'array':
                document[field_name] = [random.randint(1, 100) for _ in range(random.randint(1, 5))]
            elif field_type == 'object':
                document[field_name] = {
                    'nested_id': str(uuid.uuid4()),
                    'nested_value': random.randint(1, 1000),
                    'nested_flag': random.choice([True, False])
                }
        
        return document
    
    def generate_batch(self, batch_size: int, start_id: int = 0) -> List[Dict[str, Any]]:
        """
        Generate a batch of documents.
        
        Args:
            batch_size: Number of documents to generate
            start_id: Starting ID for sequential document IDs
            
        Returns:
            List of generated documents
        """
        documents = []
        for i in range(batch_size):
            doc_id = f"doc_{start_id + i:08d}"
            documents.append(self.generate_document(doc_id))
        
        logger.debug("Generated document batch", batch_size=batch_size, start_id=start_id)
        return documents
    
    def get_sample_queries(self) -> List[Dict[str, Any]]:
        """
        Get sample queries for performance testing.
        
        Returns:
            List of query patterns for testing
        """
        return [
            {'category': random.choice(self.categories)},
            {'status': random.choice(self.statuses)},
            {'region': random.choice(self.regions)},
            {'category': random.choice(self.categories), 'status': random.choice(self.statuses)},
            {'timestamp': {'$gte': (datetime.utcnow() - timedelta(hours=1)).isoformat()}},
        ]
