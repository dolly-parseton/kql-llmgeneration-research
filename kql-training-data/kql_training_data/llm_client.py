"""LLM client for interacting with LMStudio API."""

import json
import re
import requests
from typing import Dict, Any, Optional, List, Tuple


class LLMClient:
    """Client for interacting with LMStudio's OpenAI-compatible API."""

    def __init__(self, base_url: str = "http://localhost:1234", timeout: int = 300):
        """
        Initialize LLM client.

        Args:
            base_url: Base URL for the LMStudio API
            timeout: Request timeout in seconds (default: 300)
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.api_url = f"{self.base_url}/v1/chat/completions"

    def _extract_code_blocks(self, markdown: str) -> Tuple[str, List[str]]:
        """
        Extract code blocks from markdown and replace with placeholders.

        Args:
            markdown: Markdown content

        Returns:
            Tuple of (markdown with placeholders, list of code blocks)
        """
        code_blocks = []

        # Pattern to match code blocks: ```lang\ncode\n```
        pattern = r'```[a-zA-Z]*\n(.*?)```'

        def replacer(match):
            code = match.group(1).rstrip('\n')
            placeholder = f"{{{{CODE_BLOCK_{len(code_blocks)}}}}}"
            code_blocks.append(code)
            return placeholder

        # Replace all code blocks with placeholders
        processed_markdown = re.sub(pattern, replacer, markdown, flags=re.DOTALL)

        return processed_markdown, code_blocks

    def _replace_placeholders(self, result: Dict[str, Any], code_blocks: List[str]) -> Dict[str, Any]:
        """
        Replace placeholders in examples with actual code blocks.

        Args:
            result: LLM result with placeholders
            code_blocks: List of actual code blocks

        Returns:
            Result with code blocks restored
        """
        if 'examples' not in result:
            return result

        for example in result['examples']:
            if 'code' in example:
                # Replace placeholders in the code field
                code = example['code']
                for i, block in enumerate(code_blocks):
                    placeholder = f"{{{{CODE_BLOCK_{i}}}}}"
                    code = code.replace(placeholder, block)
                example['code'] = code

        return result

    def process_documentation(
        self,
        markdown_content: str,
        source_filename: str,
        system_prompt: str,
        max_retries: int = 3
    ) -> Optional[Dict[str, Any]]:
        """
        Process documentation using the LLM with structured output.

        Args:
            markdown_content: The markdown documentation content
            source_filename: Original filename for metadata
            system_prompt: System prompt to guide the LLM
            max_retries: Maximum number of retry attempts

        Returns:
            Parsed JSON response from LLM, or None if all retries fail
        """
        # Extract code blocks and replace with placeholders
        processed_markdown, code_blocks = self._extract_code_blocks(markdown_content)

        schema = self._get_output_schema()

        user_message = f"""Process the following KQL documentation file.

Source file: {source_filename}

Documentation content:
{processed_markdown}
"""

        for attempt in range(max_retries):
            try:
                response = self._make_request(
                    system_prompt=system_prompt,
                    user_message=user_message,
                    response_format=schema
                )

                if response:
                    # Replace placeholders with actual code blocks
                    response = self._replace_placeholders(response, code_blocks)
                    # Add source_file to the response
                    response['source_file'] = source_filename
                    return response

            except json.JSONDecodeError as e:
                print(f"  ⚠ Attempt {attempt + 1}/{max_retries}: Invalid JSON response - {e}")
                if attempt < max_retries - 1:
                    continue
                else:
                    print(f"  ✗ Failed to get valid JSON after {max_retries} attempts")
                    return None

            except Exception as e:
                print(f"  ⚠ Attempt {attempt + 1}/{max_retries}: Error - {e}")
                if attempt < max_retries - 1:
                    continue
                else:
                    print(f"  ✗ Failed after {max_retries} attempts")
                    return None

        return None

    def _make_request(
        self,
        system_prompt: str,
        user_message: str,
        response_format: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Make a request to the LLM API.

        Args:
            system_prompt: System prompt
            user_message: User message
            response_format: JSON schema for structured output

        Returns:
            Parsed response or None
        """
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            "temperature": 0.1,  # Low temperature for consistent structured output
            "max_tokens": 4096,
        }

        # Add response format if provided (for structured output)
        if response_format:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": response_format
            }

        response = requests.post(
            self.api_url,
            json=payload,
            timeout=self.timeout,
            headers={"Content-Type": "application/json"}
        )
        response.raise_for_status()

        result = response.json()

        # Extract content from response
        if 'choices' in result and len(result['choices']) > 0:
            content = result['choices'][0]['message']['content']

            # Parse JSON content
            if response_format:
                return json.loads(content)
            else:
                return {"content": content}

        return None

    def _get_output_schema(self) -> Dict[str, Any]:
        """
        Get the JSON schema for structured output.

        Returns:
            JSON schema definition
        """
        return {
            "name": "kql_documentation",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "The function/operator name"
                    },
                    "category": {
                        "type": "string",
                        "enum": [
                            "tabular_operator",
                            "scalar_function",
                            "aggregation_function",
                            "window_function",
                            "plugin",
                            "visualization",
                            "other"
                        ],
                        "description": "Category of the KQL entity"
                    },
                    "description": {
                        "type": "string",
                        "description": "Concise description (1-2 sentences)"
                    },
                    "syntax": {
                        "type": "object",
                        "properties": {
                            "pattern": {
                                "type": "string",
                                "description": "Syntax pattern with placeholders"
                            },
                            "input_type": {
                                "type": "string",
                                "description": "Input data type"
                            },
                            "output_type": {
                                "type": "string",
                                "description": "Output data type"
                            }
                        },
                        "required": ["pattern", "input_type", "output_type"],
                        "additionalProperties": False
                    },
                    "parameters": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {
                                    "type": "string"
                                },
                                "type": {
                                    "type": "string"
                                },
                                "required": {
                                    "type": "boolean"
                                },
                                "description": {
                                    "type": "string"
                                },
                                "constraints": {
                                    "type": "object",
                                    "properties": {
                                        "allowed_values": {
                                            "type": "array",
                                            "items": {
                                                "anyOf": [
                                                    {"type": "string"},
                                                    {"type": "number"}
                                                ]
                                            }
                                        },
                                        "min": {
                                            "type": "number"
                                        },
                                        "max": {
                                            "type": "number"
                                        },
                                        "default": {
                                            "anyOf": [
                                                {"type": "string"},
                                                {"type": "number"},
                                                {"type": "boolean"},
                                                {"type": "null"}
                                            ]
                                        }
                                    },
                                    "additionalProperties": False
                                }
                            },
                            "required": ["name", "type", "required", "description"],
                            "additionalProperties": False
                        }
                    },
                    "related_entities": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        },
                        "description": "Related functions/operators"
                    },
                    "common_patterns": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        },
                        "description": "Common usage patterns"
                    },
                    "examples": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "code": {
                                    "type": "string",
                                    "description": "The code placeholder (e.g., {{CODE_BLOCK_0}})"
                                }
                            },
                            "required": ["code"],
                            "additionalProperties": False
                        }
                    }
                },
                "required": [
                    "name",
                    "category",
                    "description",
                    "syntax",
                    "parameters",
                    "related_entities",
                    "common_patterns",
                    "examples"
                ],
                "additionalProperties": False
            }
        }

    def get_system_prompt(self) -> str:
        """
        Get the system prompt for documentation processing.

        Returns:
            System prompt string
        """
        return """You are a KQL documentation processor. Your task is to extract structured metadata from Kusto Query Language documentation files and output valid JSON.

# Task
Analyze the provided KQL documentation and extract structured information following this schema exactly.

# Category Determination
Classify the documented entity into ONE of these categories:
- `tabular_operator`: Takes table input, produces table output (where, project, summarize, join, extend, etc.)
- `scalar_function`: Returns a single value (strlen, tostring, datetime functions, etc.)
- `aggregation_function`: Used within summarize operator (count, sum, avg, dcount, percentile, etc.)
- `window_function`: Operates over partitions with row context (row_number, prev, next, etc.)
- `plugin`: Special invocable plugins (evaluate, etc.)
- `visualization`: Render operators (render timechart, render piechart, etc.)
- `other`: If none of the above fit clearly

# Extraction Rules
1. **Name**: Extract from the title or first heading
2. **Category**: Infer from behavior description and usage context
3. **Description**: Extract the primary description, keep it concise (1-2 sentences)
4. **Syntax pattern**: Use the documented syntax, preserve placeholder names
5. **Input/output types**:
   - For operators, input is typically "table", output is "table"
   - For functions, infer from parameters and return description
   - Use "varies" if type depends on input
6. **Parameters**:
   - Extract from Parameters table/section
   - Simplify complex type descriptions (e.g., "Expression that evaluates to bool" → "bool")
   - Mark optional parameters as required: false
   - Extract constraints from descriptions (allowed values, ranges, defaults)
7. **Related entities**: Extract from "See also" sections or mentions in description
8. **Common patterns**: Infer from examples, remarks, or best practices sections
9. **Examples**:
   - Code blocks have been replaced with placeholders like {{CODE_BLOCK_0}}, {{CODE_BLOCK_1}}, etc.
   - When you see a placeholder, use it EXACTLY as the code value in your examples array
   - Each placeholder represents one code example
   - DO NOT modify or interpret the placeholders - copy them exactly

# Important
- Output ONLY valid JSON matching the schema
- Use consistent type names: string, int, long, real, bool, datetime, timespan, dynamic, table, varies
- If a field has no data, use empty array [] or empty string "" as appropriate
- Preserve parameter order from documentation
- Be accurate and thorough in extraction

# Example Processing with Placeholders

If you see documentation like:

```
## Examples

Here is a simple query:

{{CODE_BLOCK_0}}

And a more complex one:

{{CODE_BLOCK_1}}
```

You MUST output:
```json
{
  "examples": [
    {
      "code": "{{CODE_BLOCK_0}}"
    },
    {
      "code": "{{CODE_BLOCK_1}}"
    }
  ]
}
```

DO NOT try to interpret what the code does, just copy the placeholder exactly."""
