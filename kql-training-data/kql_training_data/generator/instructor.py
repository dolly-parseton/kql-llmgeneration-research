"""
Instruction generator for KQL training data.

Uses LLM to generate natural language instructions for KQL queries.
"""

import json
import requests
from typing import Dict, Any, Optional
from dataclasses import dataclass

from .assembler import AssembledQuery
from .loader import SemanticSchema


@dataclass
class GeneratedInstruction:
    """A generated instruction with metadata."""
    instruction: str
    style: str
    confidence: float = 1.0


class InstructionGenerator:
    """Generates natural language instructions for KQL queries using LLM."""

    # Instruction styles for variety
    INSTRUCTION_STYLES = [
        "task_oriented",    # "Find all failed sign-ins..."
        "question_based",   # "Which users had the most..."
        "imperative",       # "Show failed authentication events..."
        "analytical",       # "Identify accounts with brute-force patterns"
    ]

    def __init__(
        self,
        base_url: str = "http://localhost:1234",
        timeout: int = 120
    ):
        """
        Initialize the instruction generator.

        Args:
            base_url: Base URL for the LMStudio API.
            timeout: Request timeout in seconds.
        """
        self.base_url = base_url.rstrip('/')
        self.api_url = f"{self.base_url}/v1/chat/completions"
        self.timeout = timeout

    def generate(
        self,
        query: AssembledQuery,
        schema: SemanticSchema,
        style: Optional[str] = None
    ) -> Optional[GeneratedInstruction]:
        """
        Generate a natural language instruction for a query.

        Args:
            query: The assembled KQL query.
            schema: The semantic schema for context.
            style: Instruction style (random if not specified).

        Returns:
            GeneratedInstruction or None if generation failed.
        """
        import random
        selected_style = style or random.choice(self.INSTRUCTION_STYLES)

        system_prompt = self._get_system_prompt(selected_style)
        user_prompt = self._build_user_prompt(query, schema, selected_style)

        response = self._make_request(system_prompt, user_prompt)
        if not response:
            return None

        instruction = response.get("instruction", "")
        if not instruction:
            return None

        return GeneratedInstruction(
            instruction=instruction,
            style=selected_style,
            confidence=response.get("confidence", 1.0)
        )

    def _get_system_prompt(self, style: str) -> str:
        """Get the system prompt for instruction generation."""
        style_guidance = {
            "task_oriented": "Write a task-oriented instruction that describes a goal to achieve. Start with action verbs like 'Find', 'Get', 'Retrieve', 'List'.",
            "question_based": "Write a question that the query answers. Start with 'Which', 'What', 'How many', 'Who'.",
            "imperative": "Write a direct command. Start with 'Show', 'Display', 'Return', 'Get me'.",
            "analytical": "Write an analytical investigation request. Focus on security analysis, pattern detection, or anomaly identification."
        }

        return f"""You are a KQL instruction generator for training data. Your task is to create natural language instructions that describe what a KQL query does.

# Style Guidance
{style_guidance.get(style, style_guidance['task_oriented'])}

# Rules
1. The instruction should accurately describe the query's purpose and output
2. Use domain-appropriate terminology (security, authentication, events, etc.)
3. Be specific about the table/data source being queried
4. Mention key filters, aggregations, or transformations in natural language
5. Keep instructions concise but complete (1-2 sentences)
6. Do NOT include KQL syntax in the instruction
7. Focus on the business/security intent, not the technical implementation

# Output Format
Respond with valid JSON:
{{
  "instruction": "Your natural language instruction here",
  "confidence": 0.95
}}

The confidence score (0.0-1.0) indicates how well the instruction matches the query."""

    def _build_user_prompt(
        self,
        query: AssembledQuery,
        schema: SemanticSchema,
        style: str
    ) -> str:
        """Build the user prompt with query context."""
        # Get relevant semantic concepts
        concepts_used = self._identify_concepts_used(query, schema)

        # Build context about the table
        table_context = f"""
Table: {schema.table}
Description: {schema.description}
"""

        # Add information about filters/operations
        operations = []
        for prim_id in query.primitives_used:
            if "where.temporal" in prim_id:
                operations.append("temporal filtering (time range)")
            elif "where.numeric" in prim_id:
                operations.append("numeric filtering")
            elif "where.string" in prim_id:
                operations.append("string filtering")
            elif "where.categorical" in prim_id:
                operations.append("categorical filtering")
            elif "summarize.count" in prim_id:
                operations.append("counting/aggregation")
            elif "summarize.dcount" in prim_id:
                operations.append("distinct counting")
            elif "summarize" in prim_id:
                operations.append("aggregation")
            elif "extend" in prim_id:
                operations.append("column derivation")
            elif "project" in prim_id:
                operations.append("column selection")

        ops_str = ", ".join(set(operations)) if operations else "filtering and selection"

        return f"""Generate a {style.replace('_', ' ')} instruction for this KQL query.

{table_context}

Query:
```kql
{query.query}
```

Composition Pattern: {query.composition_pattern}
Key Operations: {ops_str}
Semantic Concepts: {', '.join(concepts_used) if concepts_used else 'general filtering'}

Generate a natural language instruction that someone would use to request this query result."""

    def _identify_concepts_used(
        self,
        query: AssembledQuery,
        schema: SemanticSchema
    ) -> list:
        """Identify semantic concepts that apply to the query."""
        concepts = []

        query_lower = query.query.lower()

        for concept_name, concept_def in schema.semantic_concepts.items():
            # Simple heuristic: check if filter patterns appear in query
            filter_pattern = concept_def.get("filter", "")
            if filter_pattern:
                # Extract column names and values from filter
                # This is a simplified check
                if any(col.lower() in query_lower for col in filter_pattern.split()):
                    concepts.append(concept_name.replace("_", " "))

        return concepts[:3]  # Limit to top 3 for prompt brevity

    def _make_request(
        self,
        system_prompt: str,
        user_prompt: str
    ) -> Optional[Dict[str, Any]]:
        """Make a request to the LLM API."""
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.7,  # Moderate temperature for variety
            "max_tokens": 256,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "instruction_output",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "instruction": {
                                "type": "string",
                                "description": "Natural language instruction"
                            },
                            "confidence": {
                                "type": "number",
                                "description": "Confidence score 0.0-1.0"
                            }
                        },
                        "required": ["instruction", "confidence"],
                        "additionalProperties": False
                    }
                }
            }
        }

        try:
            response = requests.post(
                self.api_url,
                json=payload,
                timeout=self.timeout,
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()

            result = response.json()

            if 'choices' in result and len(result['choices']) > 0:
                content = result['choices'][0]['message']['content']
                return json.loads(content)

        except requests.exceptions.RequestException as e:
            print(f"  LLM request failed: {e}")
        except json.JSONDecodeError as e:
            print(f"  Failed to parse LLM response: {e}")

        return None

    def generate_batch(
        self,
        queries: list,
        schemas: Dict[str, SemanticSchema]
    ) -> list:
        """
        Generate instructions for a batch of queries.

        Args:
            queries: List of AssembledQuery objects.
            schemas: Dict mapping table names to schemas.

        Returns:
            List of (query, instruction) tuples.
        """
        results = []

        for query in queries:
            schema = schemas.get(query.table)
            if not schema:
                continue

            instruction = self.generate(query, schema)
            if instruction:
                results.append((query, instruction))

        return results
