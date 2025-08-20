from setuptools import setup, find_packages

setup(
    name="aws-performance-evaluation",
    version="1.0.0",
    description="Framework for evaluating data store performance with AWS MSK streaming data",
    author="AWS Performance Evaluation Team",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    python_requires=">=3.9",
    install_requires=[
        "boto3>=1.34.0",
        "kafka-python>=2.0.2",
        "pymongo>=4.6.0",
        "psycopg2-binary>=2.9.9",
        "asyncio>=3.4.3",
        "aiohttp>=3.9.0",
        "numpy>=1.24.0",
        "pandas>=2.0.0",
        "faker>=22.0.0",
        "jsonschema>=4.20.0",
        "prometheus-client>=0.19.0",
        "structlog>=23.2.0",
        "couchbase>=4.2.0",
        "motor>=3.3.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.4.0",
            "pytest-asyncio>=0.23.0",
            "black>=23.12.0",
            "flake8>=7.0.0",
        ]
    },
    entry_points={
        "console_scripts": [
            "perf-test=src.testing.performance_tester:main",
            "data-producer=src.data_generation.data_producer:main",
            "results-aggregator=src.reporting.results_aggregator:main",
        ]
    },
)
