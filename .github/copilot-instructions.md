# GitHub Copilot Development Instructions

## Project Overview

We are developing an **AWS Performance Evaluation Framework** - a containerized system that evaluates and compares the performance of various data stores when consuming streaming data from AWS MSK (Managed Streaming for Apache Kafka).

### What We're Building
- A complete infrastructure-as-code solution using CloudFormation
- Docker containers for data production, testing, and results aggregation
- Performance testing framework for 4 data stores: DocumentDB, DynamoDB, MongoDB Atlas, and Couchbase Capella
- Automated deployment and cleanup scripts for both PowerShell and Bash
- Comprehensive reporting and metrics collection system

### Business Objective
Enable organizations to make data-driven decisions about which data store best fits their streaming data workloads by providing standardized, repeatable performance benchmarks.

## Project Scope & Boundaries

### In Scope
- AWS infrastructure deployment (VPC, MSK, DocumentDB, DynamoDB, ECS)
- Integration with third-party cloud services (MongoDB Atlas, Couchbase Capella)
- Performance testing for write, read-by-key, read-by-query, and replication scenarios
- Results aggregation and comparative reporting
- Cross-platform deployment scripts (Windows PowerShell + Linux/macOS Bash)
- Cost optimization through appropriate resource sizing

### Out of Scope
- On-premises data store deployments
- Real-time streaming analytics beyond performance metrics
- Custom data store implementations
- Production-grade high availability configurations
- Advanced security features beyond basic VPC isolation

## Global Development Guidelines

### Code Quality
- **Be concise**: Write clear, readable code with minimal complexity
- **Follow DRY principles**: Avoid code duplication across components
- **Use descriptive naming**: Variables, functions, and resources should be self-documenting
- **Error handling**: Always include proper error handling and meaningful error messages
- **Documentation**: Every function and class should have clear docstrings

### Architecture Principles
- **Infrastructure as Code**: All AWS resources defined in CloudFormation templates
- **Containerization**: All application logic runs in Docker containers
- **Configuration-driven**: Use environment variables for all configurable parameters
- **Idempotent operations**: Scripts should be safe to run multiple times
- **Resource cleanup**: Always provide cleanup mechanisms to avoid unexpected costs

### Technology Stack Standards
- **Python 3.9+** for all application code
- **AWS CloudFormation** for infrastructure provisioning
- **Docker** for containerization
- **ECS Fargate** for serverless container execution
- **S3** for results storage and sharing

## Code Structure & Architecture

### Directory Organization
```
/
├── README.md                    # Project overview and quick start
├── requirements.txt             # Python dependencies
├── setup.py                    # Package configuration
├── config/
│   └── env.template            # Environment configuration template
├── docs/
│   ├── architecture.md         # Detailed architecture documentation
│   └── setup.md               # Setup and deployment guide
├── infrastructure/
│   └── cloudformation/         # AWS infrastructure templates
│       ├── networking.yaml     # VPC, subnets, security groups
│       ├── msk-cluster.yaml    # MSK cluster and configuration
│       ├── documentdb.yaml     # DocumentDB cluster
│       ├── dynamodb.yaml       # DynamoDB table with indexes
│       └── ecs-cluster.yaml    # ECS cluster, tasks, ECR repos
├── scripts/
│   ├── deploy.sh/.ps1         # Infrastructure deployment
│   ├── run_tests.sh/.ps1      # Test execution orchestration
│   └── cleanup.sh/.ps1        # Resource cleanup
└── src/
    ├── __init__.py
    └── config/
        ├── __init__.py
        └── settings.py         # Centralized configuration management
```

### Infrastructure Dependencies
The CloudFormation stacks have specific dependencies that must be followed:
1. **networking.yaml** (base VPC and subnets)
2. **msk-cluster.yaml** (depends on networking)
3. **documentdb.yaml** (depends on networking)
4. **dynamodb.yaml** (standalone)
5. **ecs-cluster.yaml** (depends on all above for cross-stack references)

### Configuration Management
- All configuration is centralized in [`src/config/settings.py`](src/config/settings.py)
- Environment variables are defined in [`config/env.template`](config/env.template)
- Scripts automatically populate deployment-specific values
- Configuration is organized into logical groups: AWS, ThirdParty, Test, ECS

### Cross-Platform Compatibility
- Maintain both PowerShell (.ps1) and Bash (.sh) versions of all scripts
- Use platform-appropriate conventions (PowerShell verbs vs Unix commands)
- Ensure identical functionality across both platforms
- Test on both Windows and Unix environments

## Development Patterns

### CloudFormation Templates
- Use consistent parameter naming: `ProjectName` for resource prefixes
- Export values for cross-stack references: `!Sub "${ProjectName}-Resource-Name"`
- Include comprehensive resource tagging with `Project` and `Name` tags
- Use appropriate deletion policies (especially for data stores)
- Include CloudWatch monitoring and alarms where applicable

### Script Development
- Start with environment validation and error checking
- Use functions for reusable operations (e.g., `delete_stack`, `run_ecs_task`)
- Provide clear progress indicators and colored output
- Include comprehensive error messages with troubleshooting hints
- Support both interactive and automated execution modes

### Python Application Code
- Use dataclasses for configuration structures
- Implement proper logging with structured logging (structlog)
- Follow async patterns for I/O operations
- Use type hints for all function parameters and return values
- Implement graceful shutdown and resource cleanup

### Container Development
- Create separate containers for each major function (producer, tester, aggregator)
- Use multi-stage builds for optimal image sizes
- Include health checks and proper signal handling
- Environment-driven configuration (no hardcoded values)
- Comprehensive logging to stdout for ECS CloudWatch integration

## Testing & Validation

### Infrastructure Testing
- Validate CloudFormation templates before deployment
- Test cross-stack references and dependency ordering
- Verify security group rules and network connectivity
- Validate resource cleanup completeness

### Application Testing
- Unit tests for core data generation and testing logic
- Integration tests with actual data stores
- Performance regression testing
- Error scenario testing (network failures, timeouts)

## Security Considerations

- Use least-privilege IAM policies
- Store sensitive values in environment variables (not code)
- Disable unnecessary DocumentDB TLS for performance testing
- Use VPC endpoints to minimize data transfer costs
- Implement proper security group rules with minimal required access

## Cost Optimization

- Use Fargate Spot capacity for non-critical workloads
- Implement S3 lifecycle policies for results cleanup
- Size resources appropriately for testing (not production)
- Provide clear cost estimates in documentation
- Include automated cleanup to prevent resource drift

## Error Handling Patterns

- Always check AWS CLI command exit codes
- Provide meaningful error messages with next-step guidance
- Log errors to both console and CloudWatch
- Include retry logic for transient failures
- Fail fast on configuration errors

## Future Extensibility

When adding new features:
- Follow the established configuration pattern in [`settings.py`](src/config/settings.py)
- Add new CloudFormation templates to the infrastructure directory
- Update both PowerShell and Bash script versions
- Include appropriate documentation updates
- Consider cost implications and include in estimates

This framework is designed to be a reference implementation that can be extended to support additional data stores, test scenarios, or deployment environments while maintaining consistency and reliability.