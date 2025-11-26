"""Markdown parser for KQL queries in code blocks"""

import re
from typing import List, Dict, Any


class MarkdownParser:
    """Parser for .md files containing KQL queries in code blocks"""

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
    def extract_code_blocks(content: str) -> List[tuple[str, int]]:
        """
        Extract code blocks from markdown content.

        Args:
            content: Markdown file content

        Returns:
            List of tuples (code_block_content, starting_line_number)
        """
        lines = content.split('\n')
        code_blocks = []
        in_code_block = False
        current_block_lines = []
        current_block_start = 0
        fence_pattern = re.compile(r'^```(\w*)$')

        line_num = 0
        while line_num < len(lines):
            line = lines[line_num]
            fence_match = fence_pattern.match(line.strip())

            if fence_match and not in_code_block:
                # Start of fenced code block
                in_code_block = True
                current_block_start = line_num + 2  # +1 for next line, +1 for 1-indexed
                current_block_lines = []
                line_num += 1
                continue

            elif fence_match and in_code_block:
                # End of fenced code block
                in_code_block = False
                if current_block_lines:
                    code_block_content = '\n'.join(current_block_lines)
                    if MarkdownParser.has_kql_indicators(code_block_content):
                        code_blocks.append((code_block_content, current_block_start))
                current_block_lines = []
                line_num += 1
                continue

            elif in_code_block:
                # Inside code block - collect the line
                current_block_lines.append(line)
                line_num += 1
                continue

            line_num += 1

        # If we're still in a code block at end of file, capture it
        if in_code_block and current_block_lines:
            code_block_content = '\n'.join(current_block_lines)
            if MarkdownParser.has_kql_indicators(code_block_content):
                code_blocks.append((code_block_content, current_block_start))

        return code_blocks

    @classmethod
    def parse_file(cls, file_path: str) -> List[Dict[str, Any]]:
        """
        Parse a markdown file and extract all KQL queries from code blocks.

        Args:
            file_path: Path to the .md file

        Returns:
            List of dictionaries containing query data
        """
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except UnicodeDecodeError:
            # Try with different encoding
            try:
                with open(file_path, 'r', encoding='latin-1') as f:
                    content = f.read()
            except Exception as e:
                print(f"Warning: Failed to read markdown file {file_path}: {e}")
                return []

        code_blocks = cls.extract_code_blocks(content)
        results = []

        for code_content, start_line in code_blocks:
            cleaned_query = cls.strip_redundant_whitespace(code_content)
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
