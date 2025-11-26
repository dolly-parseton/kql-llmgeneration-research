"""
KQL Training Data Generator

Generates KQL queries with natural language instructions using:
- Primitives (atomic KQL patterns)
- Composition rules (how primitives combine)
- Semantic schemas (table-specific knowledge)
"""

from .generator import QueryGenerator

__all__ = ["QueryGenerator"]
