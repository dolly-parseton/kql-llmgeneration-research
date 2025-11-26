"""KQL file parser"""

import re
from pathlib import Path
from typing import List, Dict, Any


class KQLParser:
    """Parser for .kql files containing KQL queries"""

    @staticmethod
    def has_kql_indicators(text: str) -> bool:
        """
        Check if text contains KQL indicators (pipe operator and common keywords).

        Args:
            text: Text to check

        Returns:
            True if KQL indicators are present
        """
        if '|' not in text:
            return False

        kql_keywords = ['where', 'project', 'summarize', 'extend', 'join', 'union', 'sort', 'top', 'let']
        return any(keyword in text.lower() for keyword in kql_keywords)

    @staticmethod
    def strip_redundant_whitespace(text: str) -> str:
        """
        Strip redundant whitespace while preserving structure.

        Args:
            text: Text to clean

        Returns:
            Cleaned text
        """
        # Remove trailing whitespace from each line
        lines = [line.rstrip() for line in text.split('\n')]

        # Remove leading/trailing empty lines
        while lines and not lines[0]:
            lines.pop(0)
        while lines and not lines[-1]:
            lines.pop()

        return '\n'.join(lines)

    @staticmethod
    def split_queries(content: str) -> List[tuple[str, int]]:
        """
        Split content into separate queries based on 2+ empty lines.

        Args:
            content: File content

        Returns:
            List of tuples (query_text, starting_line_number)
        """
        lines = content.split('\n')
        queries = []
        current_query_lines = []
        current_query_start = 1
        empty_line_count = 0

        for line_num, line in enumerate(lines, start=1):
            is_empty = not line.strip() or line.strip().startswith('//')

            if not line.strip():
                empty_line_count += 1
            else:
                empty_line_count = 0

            # If we have 2+ consecutive empty lines and a current query, save it
            if empty_line_count >= 2 and current_query_lines:
                query_text = '\n'.join(current_query_lines)
                if KQLParser.has_kql_indicators(query_text):
                    queries.append((query_text, current_query_start))
                current_query_lines = []
                current_query_start = line_num + 1
            elif not is_empty or line.strip().startswith('//'):
                # Add non-empty lines or comment lines to current query
                if not current_query_lines:
                    current_query_start = line_num
                current_query_lines.append(line)

        # Add the last query if it exists
        if current_query_lines:
            query_text = '\n'.join(current_query_lines)
            if KQLParser.has_kql_indicators(query_text):
                queries.append((query_text, current_query_start))

        return queries

    @classmethod
    def parse_file(cls, file_path: str) -> List[Dict[str, Any]]:
        """
        Parse a .kql file and extract all queries.

        Args:
            file_path: Path to the .kql file

        Returns:
            List of dictionaries containing query data
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        queries = cls.split_queries(content)
        results = []

        for query_text, start_line in queries:
            cleaned_query = cls.strip_redundant_whitespace(query_text)
            num_lines = len(cleaned_query.split('\n'))

            result = {
                'source': file_path,
                'type': 'KQL_QUERY',
                'query': cleaned_query,
                'metadata': {
                    'starting_line': start_line,
                    'num_lines': num_lines
                }
            }
            results.append(result)

        return results
