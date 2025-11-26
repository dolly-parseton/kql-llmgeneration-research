"""KQL Query Validator using Kusto.Language library via pythonnet"""

import os
from pathlib import Path
from typing import Dict, List, Any, Optional
import sys

# Configure pythonnet to use CoreCLR (.NET Core) runtime
from pythonnet import set_runtime
from clr_loader import get_coreclr

# Get the .NET Core runtime with explicit dotnet_root
dotnet_root = "/opt/homebrew/Cellar/dotnet/9.0.8/libexec"
rt = get_coreclr(dotnet_root=dotnet_root)
set_runtime(rt)

import clr

# Add reference to the Kusto.Language DLL
_dll_path = Path(__file__).parent.parent.parent.parent / "Kusto-Query-Language" / "src" / "Kusto.Language" / "bin" / "Release" / "netstandard2.1" / "Kusto.Language.dll"

if not _dll_path.exists():
    raise FileNotFoundError(f"Kusto.Language.dll not found at {_dll_path}. Please build the library first.")

clr.AddReference(str(_dll_path))

# Import Kusto.Language namespaces
from Kusto.Language import KustoCode
from Kusto.Language.Symbols import GlobalState
from System.Collections.Generic import IEnumerable


class QueryValidator:
    """
    Validates KQL queries using the Microsoft Kusto.Language library.

    This class provides a Python interface to the .NET Kusto.Language parser
    and semantic analyzer.
    """

    def __init__(self, global_state: Optional[Any] = None):
        """
        Initialize the validator.

        Args:
            global_state: Optional GlobalState instance for semantic analysis.
                         If None, uses default state (syntax-only validation).
        """
        self.global_state = global_state or GlobalState.Default

    def validate_query(self, query_text: str, with_semantics: bool = False) -> Dict[str, Any]:
        """
        Validate a KQL query and return diagnostic information.

        Args:
            query_text: The KQL query string to validate
            with_semantics: If True, perform semantic analysis (requires schema)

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
                        'length': int
                    }
                ],
                'metadata': {
                    'has_syntax_errors': bool,
                    'has_semantic_errors': bool,
                    'syntax_nodes_count': int
                }
            }
        """
        try:
            # Parse with or without semantic analysis
            if with_semantics:
                code = KustoCode.ParseAndAnalyze(query_text, self.global_state)
            else:
                code = KustoCode.Parse(query_text)

            # Get diagnostics
            diagnostics = code.GetDiagnostics()

            # Convert diagnostics to Python objects
            diagnostic_list = []
            has_syntax_errors = False
            has_semantic_errors = False

            for i in range(diagnostics.Count):
                diag = diagnostics[i]
                severity = str(diag.Severity)

                diagnostic_info = {
                    'message': diag.Message,
                    'severity': severity,
                    'start': diag.Start,
                    'length': diag.Length,
                    'code': diag.Code if hasattr(diag, 'Code') else None
                }
                diagnostic_list.append(diagnostic_info)

                # Track error types
                if severity == 'Error':
                    if diag.Code and diag.Code.startswith('KS'):
                        has_semantic_errors = True
                    else:
                        has_syntax_errors = True

            # Count syntax nodes
            syntax_nodes_count = self._count_syntax_nodes(code.Syntax)

            return {
                'is_valid': diagnostics.Count == 0,
                'query': query_text,
                'diagnostics': diagnostic_list,
                'metadata': {
                    'has_syntax_errors': has_syntax_errors,
                    'has_semantic_errors': has_semantic_errors,
                    'syntax_nodes_count': syntax_nodes_count,
                    'with_semantics': with_semantics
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
                    'with_semantics': with_semantics
                }
            }

    def _count_syntax_nodes(self, syntax_node) -> int:
        """
        Recursively count syntax nodes in the parse tree.

        Args:
            syntax_node: The root syntax node

        Returns:
            Total count of syntax nodes
        """
        try:
            count = 1  # Count this node

            # Get child count
            if hasattr(syntax_node, 'ChildCount'):
                for i in range(syntax_node.ChildCount):
                    child = syntax_node.GetChild(i)
                    if child is not None:
                        count += self._count_syntax_nodes(child)

            return count
        except Exception:
            return 1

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
