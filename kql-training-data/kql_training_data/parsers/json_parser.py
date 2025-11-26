"""JSON/ARM template parser"""

import json
from typing import List, Dict, Any, Tuple


class JSONParser:
    """Parser for JSON files including ARM templates with KQL queries"""

    @staticmethod
    def unescape_json_string(value: str) -> str:
        """
        Unescape JSON-formatted multiline strings.

        Args:
            value: JSON string that may contain escape sequences

        Returns:
            Unescaped string
        """
        # JSON strings in ARM templates often have escaped newlines and quotes
        # We need to properly decode these
        try:
            # If it's a valid JSON string literal, parse it
            if value.startswith('"') and value.endswith('"'):
                return json.loads(value)
            else:
                # Otherwise just decode common escape sequences
                return value.replace('\\n', '\n').replace('\\r', '\r').replace('\\"', '"').replace('\\\\', '\\')
        except json.JSONDecodeError:
            # If parsing fails, return as-is with basic unescaping
            return value.replace('\\n', '\n').replace('\\r', '\r').replace('\\"', '"').replace('\\\\', '\\')

    @staticmethod
    def find_query_fields(data: Any, path: str = "") -> List[Tuple[str, str]]:
        """
        Recursively find all 'query' fields in JSON data.

        Args:
            data: JSON data structure (dict, list, or scalar)
            path: Current path in jq-like notation

        Returns:
            List of tuples (field_path, query_content)
        """
        queries = []

        if isinstance(data, dict):
            for key, value in data.items():
                # Build jq-like path
                if path:
                    # Escape keys that need it in jq notation
                    if ' ' in key or '-' in key or key[0].isdigit():
                        current_path = f'{path}["{key}"]'
                    else:
                        current_path = f"{path}.{key}"
                else:
                    current_path = f".{key}"

                if key.lower() == 'query' and isinstance(value, str):
                    # Unescape JSON-formatted strings
                    unescaped_query = JSONParser.unescape_json_string(value)
                    queries.append((current_path, unescaped_query))
                else:
                    # Recurse into nested structures
                    queries.extend(JSONParser.find_query_fields(value, current_path))

        elif isinstance(data, list):
            for idx, item in enumerate(data):
                current_path = f"{path}[{idx}]" if path else f"[{idx}]"
                queries.extend(JSONParser.find_query_fields(item, current_path))

        return queries

    @classmethod
    def parse_file(cls, file_path: str) -> List[Dict[str, Any]]:
        """
        Parse a JSON file (including ARM templates) and extract all queries.

        Args:
            file_path: Path to the JSON file

        Returns:
            List of dictionaries containing query data
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            print(f"Warning: Failed to parse JSON file {file_path}: {e}")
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
