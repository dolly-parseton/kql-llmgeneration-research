"""YAML analytics rule parser"""

import yaml
from typing import List, Dict, Any, Tuple


class YAMLParser:
    """Parser for YAML files containing analytics rules with KQL queries"""

    @staticmethod
    def find_query_fields(data: Any, path: str = "") -> List[Tuple[str, str]]:
        """
        Recursively find all 'query' fields in YAML data.

        Args:
            data: YAML data structure (dict, list, or scalar)
            path: Current path in dot notation

        Returns:
            List of tuples (field_path, query_content)
        """
        queries = []

        if isinstance(data, dict):
            for key, value in data.items():
                current_path = f"{path}.{key}" if path else key

                if key.lower() == 'query' and isinstance(value, str):
                    queries.append((current_path, value))
                else:
                    # Recurse into nested structures
                    queries.extend(YAMLParser.find_query_fields(value, current_path))

        elif isinstance(data, list):
            for idx, item in enumerate(data):
                current_path = f"{path}[{idx}]"
                queries.extend(YAMLParser.find_query_fields(item, current_path))

        return queries

    @classmethod
    def parse_file(cls, file_path: str) -> List[Dict[str, Any]]:
        """
        Parse a YAML file and extract all queries.

        Args:
            file_path: Path to the YAML file

        Returns:
            List of dictionaries containing query data
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            print(f"Warning: Failed to parse YAML file {file_path}: {e}")
            return []

        if data is None:
            return []

        queries = cls.find_query_fields(data)
        results = []

        for field_path, query_content in queries:
            # Strip leading/trailing whitespace but preserve internal structure
            query_content = query_content.strip()

            result = {
                'source': file_path,
                'type': 'ANALYTICS_RULE',
                'query': query_content,
                'metadata': {
                    'field_path': field_path
                }
            }
            results.append(result)

        return results
