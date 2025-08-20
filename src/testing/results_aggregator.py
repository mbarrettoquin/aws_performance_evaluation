"""
Results aggregation and reporting module.
"""

import json
import csv
import io
from typing import Dict, Any, List, Optional
from datetime import datetime
from dataclasses import asdict
import boto3
import structlog

from .performance_tester import TestMetrics
from ..config.settings import settings

logger = structlog.get_logger(__name__)


class ResultsAggregator:
    """Aggregates and reports performance test results."""
    
    def __init__(self):
        self.s3_client = boto3.client('s3', region_name=settings.aws.region)
        self.results: List[TestMetrics] = []
    
    def add_results(self, results: List[TestMetrics]) -> None:
        """Add test results to the aggregator."""
        self.results.extend(results)
        logger.info("Added test results", count=len(results))
    
    def generate_summary_report(self) -> Dict[str, Any]:
        """
        Generate comprehensive summary report.
        
        Returns:
            Dictionary containing summary statistics and comparisons
        """
        if not self.results:
            return {"error": "No test results available"}
        
        # Group results by datastore and operation
        grouped_results = self._group_results()
        
        summary = {
            "test_execution": {
                "timestamp": datetime.utcnow().isoformat(),
                "total_tests": len(self.results),
                "datastores_tested": list(grouped_results.keys()),
                "test_duration_total_seconds": sum(r.duration_seconds for r in self.results)
            },
            "performance_summary": self._generate_performance_summary(grouped_results),
            "detailed_results": self._generate_detailed_results(grouped_results),
            "recommendations": self._generate_recommendations(grouped_results)
        }
        
        return summary
    
    def _group_results(self) -> Dict[str, Dict[str, TestMetrics]]:
        """Group results by datastore and operation type."""
        grouped = {}
        
        for result in self.results:
            datastore = result.datastore_type
            operation = result.operation_type
            
            if datastore not in grouped:
                grouped[datastore] = {}
            
            grouped[datastore][operation] = result
        
        return grouped
    
    def _generate_performance_summary(self, grouped_results: Dict[str, Dict[str, TestMetrics]]) -> Dict[str, Any]:
        """Generate performance summary with comparisons."""
        summary = {}
        
        # For each operation type, compare across datastores
        all_operations = set()
        for datastore_results in grouped_results.values():
            all_operations.update(datastore_results.keys())
        
        for operation in all_operations:
            operation_results = []
            for datastore, results in grouped_results.items():
                if operation in results:
                    operation_results.append((datastore, results[operation]))
            
            if operation_results:
                summary[operation] = self._compare_operation_results(operation_results)
        
        return summary
    
    def _compare_operation_results(self, operation_results: List[tuple]) -> Dict[str, Any]:
        """Compare results for a specific operation across datastores."""
        comparison = {
            "datastores_compared": len(operation_results),
            "metrics_comparison": {},
            "rankings": {}
        }
        
        # Extract metrics for comparison
        metrics_data = {}
        for datastore, result in operation_results:
            metrics_data[datastore] = {
                "operations_per_second": result.operations_per_second,
                "average_latency_ms": result.average_latency_ms,
                "p95_latency_ms": result.p95_latency_ms,
                "p99_latency_ms": result.p99_latency_ms,
                "error_rate": result.error_rate,
                "successful_operations": result.successful_operations
            }
        
        comparison["metrics_comparison"] = metrics_data
        
        # Generate rankings
        comparison["rankings"] = {
            "highest_throughput": self._rank_by_metric(metrics_data, "operations_per_second", reverse=True),
            "lowest_latency": self._rank_by_metric(metrics_data, "average_latency_ms", reverse=False),
            "lowest_p95_latency": self._rank_by_metric(metrics_data, "p95_latency_ms", reverse=False),
            "lowest_error_rate": self._rank_by_metric(metrics_data, "error_rate", reverse=False)
        }
        
        return comparison
    
    def _rank_by_metric(self, metrics_data: Dict[str, Dict], metric_name: str, reverse: bool = True) -> List[Dict[str, Any]]:
        """Rank datastores by a specific metric."""
        rankings = []
        
        for datastore, metrics in metrics_data.items():
            rankings.append({
                "datastore": datastore,
                "value": metrics.get(metric_name, 0),
                "metric": metric_name
            })
        
        rankings.sort(key=lambda x: x["value"], reverse=reverse)
        
        # Add rank positions
        for i, ranking in enumerate(rankings):
            ranking["rank"] = i + 1
        
        return rankings
    
    def _generate_detailed_results(self, grouped_results: Dict[str, Dict[str, TestMetrics]]) -> Dict[str, Any]:
        """Generate detailed results for each datastore and operation."""
        detailed = {}
        
        for datastore, operations in grouped_results.items():
            detailed[datastore] = {}
            
            for operation, result in operations.items():
                detailed[datastore][operation] = {
                    "test_configuration": {
                        "operation_type": result.operation_type,
                        "duration_seconds": result.duration_seconds,
                        "total_operations": result.total_operations
                    },
                    "performance_metrics": {
                        "operations_per_second": result.operations_per_second,
                        "successful_operations": result.successful_operations,
                        "failed_operations": result.failed_operations,
                        "error_rate": result.error_rate
                    },
                    "latency_metrics": {
                        "average_latency_ms": result.average_latency_ms,
                        "min_latency_ms": result.min_latency_ms,
                        "max_latency_ms": result.max_latency_ms,
                        "p95_latency_ms": result.p95_latency_ms,
                        "p99_latency_ms": result.p99_latency_ms
                    },
                    "test_timing": {
                        "start_time": result.start_time.isoformat() if result.start_time else None,
                        "end_time": result.end_time.isoformat() if result.end_time else None
                    }
                }
        
        return detailed
    
    def _generate_recommendations(self, grouped_results: Dict[str, Dict[str, TestMetrics]]) -> Dict[str, str]:
        """Generate recommendations based on test results."""
        recommendations = {}
        
        # Find best performers for each operation type
        all_operations = set()
        for datastore_results in grouped_results.values():
            all_operations.update(datastore_results.keys())
        
        for operation in all_operations:
            operation_results = []
            for datastore, results in grouped_results.items():
                if operation in results:
                    operation_results.append((datastore, results[operation]))
            
            if operation_results:
                # Find best throughput
                best_throughput = max(operation_results, key=lambda x: x[1].operations_per_second)
                # Find best latency
                best_latency = min(operation_results, key=lambda x: x[1].average_latency_ms)
                # Find most reliable (lowest error rate)
                best_reliability = min(operation_results, key=lambda x: x[1].error_rate)
                
                recommendations[operation] = (
                    f"For {operation} operations: "
                    f"{best_throughput[0]} offers highest throughput ({best_throughput[1].operations_per_second:.1f} ops/sec), "
                    f"{best_latency[0]} provides lowest latency ({best_latency[1].average_latency_ms:.1f}ms avg), "
                    f"{best_reliability[0]} shows best reliability ({best_reliability[1].error_rate:.1%} error rate)."
                )
        
        # Overall recommendation
        if "write" in all_operations and "read_by_id" in all_operations:
            write_results = [(ds, res["write"]) for ds, res in grouped_results.items() if "write" in res]
            read_results = [(ds, res["read_by_id"]) for ds, res in grouped_results.items() if "read_by_id" in res]
            
            if write_results and read_results:
                # Calculate combined score (weighted: 40% write throughput, 40% read latency, 20% reliability)
                combined_scores = {}
                for datastore in grouped_results.keys():
                    write_score = 0
                    read_score = 0
                    reliability_score = 0
                    
                    if "write" in grouped_results[datastore]:
                        write_metric = grouped_results[datastore]["write"]
                        write_score = write_metric.operations_per_second
                    
                    if "read_by_id" in grouped_results[datastore]:
                        read_metric = grouped_results[datastore]["read_by_id"]
                        # Lower latency is better, so invert
                        read_score = 1000 / (read_metric.average_latency_ms + 1)
                    
                    # Reliability across all operations
                    total_ops = sum(res.total_operations for res in grouped_results[datastore].values())
                    successful_ops = sum(res.successful_operations for res in grouped_results[datastore].values())
                    reliability_score = successful_ops / total_ops if total_ops > 0 else 0
                    
                    # Weighted combined score
                    combined_scores[datastore] = (
                        write_score * 0.4 + 
                        read_score * 0.4 + 
                        reliability_score * 1000 * 0.2
                    )
                
                best_overall = max(combined_scores.items(), key=lambda x: x[1])
                recommendations["overall"] = (
                    f"For balanced read/write workloads, {best_overall[0]} provides the best overall performance "
                    f"based on throughput, latency, and reliability metrics."
                )
        
        return recommendations
    
    def export_to_json(self, filename: Optional[str] = None) -> str:
        """
        Export results to JSON format.
        
        Args:
            filename: Optional filename. If not provided, generates timestamp-based name.
            
        Returns:
            JSON string of the results
        """
        if not filename:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"performance_results_{timestamp}.json"
        
        summary_report = self.generate_summary_report()
        json_data = json.dumps(summary_report, indent=2, default=str)
        
        logger.info("Exported results to JSON", filename=filename)
        return json_data
    
    def export_to_csv(self, filename: Optional[str] = None) -> str:
        """
        Export results to CSV format for easy analysis.
        
        Args:
            filename: Optional filename. If not provided, generates timestamp-based name.
            
        Returns:
            CSV string of the results
        """
        if not filename:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"performance_results_{timestamp}.csv"
        
        if not self.results:
            return ""
        
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header
        headers = [
            "datastore_type", "operation_type", "start_time", "end_time",
            "duration_seconds", "total_operations", "successful_operations",
            "failed_operations", "operations_per_second", "average_latency_ms",
            "p95_latency_ms", "p99_latency_ms", "min_latency_ms", "max_latency_ms",
            "error_rate"
        ]
        writer.writerow(headers)
        
        # Write data rows
        for result in self.results:
            row = [
                result.datastore_type,
                result.operation_type,
                result.start_time.isoformat() if result.start_time else "",
                result.end_time.isoformat() if result.end_time else "",
                result.duration_seconds,
                result.total_operations,
                result.successful_operations,
                result.failed_operations,
                result.operations_per_second,
                result.average_latency_ms,
                result.p95_latency_ms,
                result.p99_latency_ms,
                result.min_latency_ms,
                result.max_latency_ms,
                result.error_rate
            ]
            writer.writerow(row)
        
        csv_data = output.getvalue()
        output.close()
        
        logger.info("Exported results to CSV", filename=filename)
        return csv_data
    
    async def upload_to_s3(self, bucket_name: str, key_prefix: str = "performance-results") -> Dict[str, str]:
        """
        Upload results to S3 bucket.
        
        Args:
            bucket_name: S3 bucket name
            key_prefix: Prefix for S3 keys
            
        Returns:
            Dictionary with S3 URLs for uploaded files
        """
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        
        # Generate reports
        json_data = self.export_to_json()
        csv_data = self.export_to_csv()
        
        # Upload files
        json_key = f"{key_prefix}/json/performance_results_{timestamp}.json"
        csv_key = f"{key_prefix}/csv/performance_results_{timestamp}.csv"
        
        try:
            # Upload JSON
            self.s3_client.put_object(
                Bucket=bucket_name,
                Key=json_key,
                Body=json_data,
                ContentType='application/json'
            )
            
            # Upload CSV
            self.s3_client.put_object(
                Bucket=bucket_name,
                Key=csv_key,
                Body=csv_data,
                ContentType='text/csv'
            )
            
            # Generate URLs
            json_url = f"s3://{bucket_name}/{json_key}"
            csv_url = f"s3://{bucket_name}/{csv_key}"
            
            logger.info("Uploaded results to S3", 
                       json_url=json_url, 
                       csv_url=csv_url)
            
            return {
                "json_url": json_url,
                "csv_url": csv_url,
                "bucket": bucket_name,
                "timestamp": timestamp
            }
            
        except Exception as e:
            logger.error("Failed to upload results to S3", error=str(e))
            raise
    
    def generate_html_report(self) -> str:
        """
        Generate HTML report for web viewing.
        
        Returns:
            HTML string containing formatted report
        """
        summary = self.generate_summary_report()
        
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>AWS Performance Evaluation Results</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; }}
                .header {{ background-color: #f8f9fa; padding: 20px; border-radius: 5px; }}
                .section {{ margin: 20px 0; }}
                .datastore {{ background-color: #f1f3f4; padding: 15px; margin: 10px 0; border-radius: 5px; }}
                .metric {{ display: inline-block; margin: 5px 10px; }}
                .ranking {{ background-color: #e8f5e8; padding: 10px; margin: 5px 0; border-radius: 3px; }}
                table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
                th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                th {{ background-color: #f2f2f2; }}
                .recommendation {{ background-color: #fff3cd; padding: 10px; margin: 10px 0; border-radius: 5px; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>AWS Performance Evaluation Results</h1>
                <p>Generated: {summary['test_execution']['timestamp']}</p>
                <p>Total Tests: {summary['test_execution']['total_tests']}</p>
                <p>Datastores: {', '.join(summary['test_execution']['datastores_tested'])}</p>
            </div>
        """
        
        # Performance Summary
        html += "<div class='section'><h2>Performance Summary</h2>"
        for operation, data in summary.get('performance_summary', {}).items():
            html += f"<h3>{operation.replace('_', ' ').title()} Operations</h3>"
            
            # Rankings
            for ranking_type, rankings in data.get('rankings', {}).items():
                html += f"<div class='ranking'><h4>{ranking_type.replace('_', ' ').title()}</h4>"
                for rank in rankings:
                    html += f"<p>{rank['rank']}. {rank['datastore']}: {rank['value']:.2f}</p>"
                html += "</div>"
        
        html += "</div>"
        
        # Recommendations
        html += "<div class='section'><h2>Recommendations</h2>"
        for operation, recommendation in summary.get('recommendations', {}).items():
            html += f"<div class='recommendation'><h4>{operation.replace('_', ' ').title()}</h4><p>{recommendation}</p></div>"
        html += "</div>"
        
        # Detailed Results Table
        html += "<div class='section'><h2>Detailed Results</h2><table>"
        html += "<tr><th>Datastore</th><th>Operation</th><th>Ops/sec</th><th>Avg Latency (ms)</th><th>P95 Latency (ms)</th><th>Error Rate</th></tr>"
        
        for result in self.results:
            html += f"""
            <tr>
                <td>{result.datastore_type}</td>
                <td>{result.operation_type}</td>
                <td>{result.operations_per_second:.1f}</td>
                <td>{result.average_latency_ms:.1f}</td>
                <td>{result.p95_latency_ms:.1f}</td>
                <td>{result.error_rate:.1%}</td>
            </tr>
            """
        
        html += "</table></div></body></html>"
        
        return html
    
    async def upload_html_report_to_s3(self, bucket_name: str, key_prefix: str = "performance-results") -> str:
        """Upload HTML report to S3 and return public URL."""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        html_content = self.generate_html_report()
        html_key = f"{key_prefix}/html/performance_report_{timestamp}.html"
        
        try:
            self.s3_client.put_object(
                Bucket=bucket_name,
                Key=html_key,
                Body=html_content,
                ContentType='text/html'
            )
            
            html_url = f"s3://{bucket_name}/{html_key}"
            logger.info("Uploaded HTML report to S3", url=html_url)
            
            return html_url
            
        except Exception as e:
            logger.error("Failed to upload HTML report to S3", error=str(e))
            raise
