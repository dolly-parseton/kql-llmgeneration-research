"""KQL Query Validator using subprocess to call the C# validator CLI"""

import os
import json
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional


class QueryValidator:
    """
    Validates KQL queries using the Microsoft Kusto.Language library via subprocess.

    This class provides a Python interface to the .NET Kusto.Language parser
    by calling a C# CLI tool.
    """

    def __init__(self, cli_path: Optional[str] = None):
        """
        Initialize the validator.

        Args:
            cli_path: Optional path to the KqlValidatorCli.dll.
                     If None, uses default location relative to this file.
        """
        if cli_path is None:
            # Default path - assume kql-validator-cli is at same level as kql-training-data
            # __file__ = .../KQL-TrainingData/kql-training-data/kql_training_data/validator_subprocess.py
            # parent = .../KQL-TrainingData/kql-training-data/kql_training_data
            # parent.parent = .../KQL-TrainingData/kql-training-data
            # parent.parent.parent = .../KQL-TrainingData
            project_root = Path(__file__).parent.parent.parent
            cli_path = project_root / "kql-validator-cli" / "KqlValidatorCli" / "bin" / "Release" / "net9.0" / "KqlValidatorCli.dll"

        self.cli_path = Path(cli_path)

        if not self.cli_path.exists():
            raise FileNotFoundError(
                f"KqlValidatorCli.dll not found at {self.cli_path}. "
                f"Please build the C# validator CLI first:\n"
                f"  cd kql-validator-cli/KqlValidatorCli && dotnet build -c Release"
            )

    def validate_query(self, query_text: str, with_semantics: bool = False, schema_file: Optional[str] = None, schema_dir: Optional[str] = None) -> Dict[str, Any]:
        """
        Validate a KQL query and return diagnostic information.

        Args:
            query_text: The KQL query string to validate
            with_semantics: If True, perform semantic analysis (requires schema_file or schema_dir)
            schema_file: Path to schema file (.csl format) for semantic analysis
            schema_dir: Path to directory containing .csl schema files

        Returns:
            Dictionary containing validation results:
            {
                'is_valid': bool,
                'query': str,
                'diagnostics': [
                    {
                        'message': str,
                        'severity': str,
                        'start': int,
                        'length': int,
                        'code': str
                    }
                ],
                'metadata': {
                    'has_syntax_errors': bool,
                    'has_semantic_errors': bool,
                    'syntax_nodes_count': int,
                    'with_semantics': bool,
                    'tables': list[str],
                    'columns': list[dict],
                    'functions': list[str]
                }
            }
        """
        try:
            # Build command-line arguments
            cmd = ['dotnet', str(self.cli_path), '--stdin']

            if with_semantics:
                cmd.append('--with-semantics')
                if schema_dir:
                    cmd.extend(['--schema-dir', schema_dir])
                elif schema_file:
                    cmd.extend(['--schema', schema_file])

            # Call the C# validator CLI via subprocess
            result = subprocess.run(
                cmd,
                input=query_text,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode in (0, 1):  # Both success and validation errors return valid JSON
                # Parse JSON output
                validation_result = json.loads(result.stdout)
                return validation_result
            else:
                # CLI error
                return {
                    'is_valid': False,
                    'query': query_text,
                    'diagnostics': [
                        {
                            'message': f'CLI error: {result.stderr}',
                            'severity': 'Error',
                            'start': 0,
                            'length': 0,
                            'code': 'CLI_ERROR'
                        }
                    ],
                    'metadata': {
                        'has_syntax_errors': True,
                        'has_semantic_errors': False,
                        'syntax_nodes_count': 0,
                        'with_semantics': with_semantics,
                        'tables': [],
                        'columns': [],
                        'functions': []
                    }
                }

        except subprocess.TimeoutExpired:
            return {
                'is_valid': False,
                'query': query_text,
                'diagnostics': [
                    {
                        'message': 'Validation timeout (30s)',
                        'severity': 'Error',
                        'start': 0,
                        'length': 0,
                        'code': 'TIMEOUT'
                    }
                ],
                'metadata': {
                    'has_syntax_errors': True,
                    'has_semantic_errors': False,
                    'syntax_nodes_count': 0,
                    'with_semantics': with_semantics,
                    'tables': [],
                    'columns': [],
                    'functions': []
                }
            }
        except json.JSONDecodeError as e:
            return {
                'is_valid': False,
                'query': query_text,
                'diagnostics': [
                    {
                        'message': f'JSON parse error: {str(e)}',
                        'severity': 'Error',
                        'start': 0,
                        'length': 0,
                        'code': 'JSON_ERROR'
                    }
                ],
                'metadata': {
                    'has_syntax_errors': True,
                    'has_semantic_errors': False,
                    'syntax_nodes_count': 0,
                    'with_semantics': with_semantics,
                    'tables': [],
                    'columns': [],
                    'functions': []
                }
            }
        except Exception as e:
            return {
                'is_valid': False,
                'query': query_text,
                'diagnostics': [
                    {
                        'message': f'Validation error: {str(e)}',
                        'severity': 'Error',
                        'start': 0,
                        'length': 0,
                        'code': 'INTERNAL_ERROR'
                    }
                ],
                'metadata': {
                    'has_syntax_errors': True,
                    'has_semantic_errors': False,
                    'syntax_nodes_count': 0,
                    'with_semantics': with_semantics,
                    'tables': [],
                    'columns': [],
                    'functions': []
                }
            }

    def validate_batch(self, queries: List[str], with_semantics: bool = False) -> List[Dict[str, Any]]:
        """
        Validate multiple queries in batch.

        Args:
            queries: List of KQL query strings
            with_semantics: If True, perform semantic analysis

        Returns:
            List of validation results
        """
        return [self.validate_query(query, with_semantics) for query in queries]

    def get_query_complexity_score(self, query_text: str) -> int:
        """
        Calculate a simple complexity score based on syntax tree size.

        Args:
            query_text: The KQL query string

        Returns:
            Complexity score (node count)
        """
        result = self.validate_query(query_text, with_semantics=False)
        return result['metadata']['syntax_nodes_count']
