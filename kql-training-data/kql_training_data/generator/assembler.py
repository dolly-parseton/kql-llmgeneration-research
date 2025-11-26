"""
KQL query assembler for training data generation.

Assembles bound primitives into complete KQL queries.
"""

import re
from typing import List, Optional
from dataclasses import dataclass

from .binder import BoundPrimitive, BoundComposition


@dataclass
class AssembledQuery:
    """A complete assembled KQL query."""
    query: str
    table: str
    primitives_used: List[str]
    composition_pattern: str
    description: str


class QueryAssembler:
    """Assembles KQL queries from bound compositions."""

    # Platform normalization template
    NORMALIZATION_TEMPLATE = "| extend TimeGenerated = coalesce(TimeGenerated, Timestamp)"

    def assemble(
        self,
        bound_composition: BoundComposition,
        skip_normalization: bool = False
    ) -> AssembledQuery:
        """
        Assemble a complete KQL query from a bound composition.

        Args:
            bound_composition: The composition with bound primitives.
            skip_normalization: If True, skip the normalization line even if required.
                              Useful when validating against Log Analytics schemas.

        Returns:
            AssembledQuery with the complete query string.
        """
        lines = [bound_composition.schema.table]

        # Add timestamp normalization if required (and not skipped)
        if bound_composition.prepend_normalization and not skip_normalization:
            lines.append(self.NORMALIZATION_TEMPLATE)

        # Track aggregation context for summarize statements
        aggregations = []
        group_cols = []

        # Process each bound primitive
        for bound_prim in bound_composition.bound_primitives:
            if bound_prim.primitive.is_aggregation:
                # Collect aggregations for combined summarize statement
                agg_fragment = self._render_aggregation(bound_prim)
                aggregations.append(agg_fragment)

                # Track group columns
                group_col = bound_prim.bindings.get("group_col")
                if group_col and group_col not in group_cols:
                    group_cols.append(group_col)
            else:
                # If we have pending aggregations, emit summarize first
                if aggregations:
                    summarize_line = self._build_summarize_line(aggregations, group_cols)
                    lines.append(summarize_line)
                    aggregations = []
                    group_cols = []

                # Render the primitive
                rendered = self._render_primitive(bound_prim)
                if rendered:
                    lines.append(rendered)

        # Emit any remaining aggregations
        if aggregations:
            summarize_line = self._build_summarize_line(aggregations, group_cols)
            lines.append(summarize_line)

        # Build query string
        query = "\n".join(lines)

        # Generate description
        description = self._generate_description(bound_composition)

        return AssembledQuery(
            query=query,
            table=bound_composition.schema.table,
            primitives_used=bound_composition.all_primitives_used,
            composition_pattern=bound_composition.composition.composition_id,
            description=description
        )

    def _render_primitive(self, bound_prim: BoundPrimitive) -> Optional[str]:
        """Render a non-aggregation primitive to KQL."""
        template = bound_prim.primitive.template
        bindings = bound_prim.bindings

        # Handle special cases
        if bound_prim.primitive.operator == "project":
            return self._render_project(bound_prim)

        # Simple template substitution
        rendered = template
        for slot, value in bindings.items():
            placeholder = "{" + slot + "}"
            if placeholder in rendered:
                rendered = rendered.replace(placeholder, self._format_value(value))

        return rendered

    def _render_aggregation(self, bound_prim: BoundPrimitive) -> str:
        """Render an aggregation primitive to a fragment."""
        template = bound_prim.primitive.template
        bindings = bound_prim.bindings

        # Substitute values in template
        rendered = template
        for slot, value in bindings.items():
            if slot == "group_col":
                continue  # Handle separately
            placeholder = "{" + slot + "}"
            if placeholder in rendered:
                rendered = rendered.replace(placeholder, self._format_value(value))

        # Handle result column assignment
        result_col = bindings.get("result_col")
        if result_col:
            # Format as: ResultCol = aggregation()
            return f"{result_col} = {rendered}"

        return rendered

    def _build_summarize_line(
        self,
        aggregations: List[str],
        group_cols: List[str]
    ) -> str:
        """Build a complete summarize statement."""
        agg_str = ", ".join(aggregations)

        if group_cols:
            group_str = ", ".join(group_cols)
            return f"| summarize {agg_str} by {group_str}"
        else:
            return f"| summarize {agg_str}"

    def _render_project(self, bound_prim: BoundPrimitive) -> str:
        """Render a project primitive."""
        operator = bound_prim.primitive.operator
        bindings = bound_prim.bindings

        if "col_list" in bindings:
            cols = bindings["col_list"]
            if isinstance(cols, list):
                col_str = ", ".join(cols)
            else:
                col_str = cols
            return f"| {operator} {col_str}"

        elif "rename_mappings" in bindings:
            mappings = bindings["rename_mappings"]
            if isinstance(mappings, dict):
                parts = [f"{new}={old}" for new, old in mappings.items()]
                return f"| {operator} " + ", ".join(parts)

        return f"| {operator}"

    def _format_value(self, value) -> str:
        """Format a value for KQL."""
        if isinstance(value, list):
            # Format as KQL list
            formatted_items = []
            for item in value:
                if isinstance(item, str):
                    formatted_items.append(f'"{item}"')
                else:
                    formatted_items.append(str(item))
            return ", ".join(formatted_items)

        elif isinstance(value, str):
            return value

        elif isinstance(value, (int, float)):
            return str(value)

        elif isinstance(value, dict):
            # For object values, convert to appropriate format
            return str(value)

        return str(value)

    def _generate_description(self, bound_composition: BoundComposition) -> str:
        """Generate a description of what the query does."""
        parts = [
            f"Query on {bound_composition.schema.table}",
            f"using {bound_composition.composition.composition_id} pattern"
        ]

        # Add primitive descriptions
        prim_descs = [bp.description for bp in bound_composition.bound_primitives if bp.description]
        if prim_descs:
            parts.append("Steps: " + "; ".join(prim_descs[:3]))

        return ". ".join(parts)


class QueryFormatter:
    """Formats KQL queries for readability."""

    @staticmethod
    def format_query(query: str) -> str:
        """
        Format a KQL query for better readability.

        - Ensures consistent newlines after pipes
        - Aligns multi-line summarize statements
        """
        lines = query.split("\n")
        formatted_lines = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Handle summarize with multiple aggregations
            if line.startswith("| summarize") and ", " in line:
                # Check if it's a complex summarize
                if line.count(",") > 1:
                    line = QueryFormatter._format_summarize(line)

            formatted_lines.append(line)

        return "\n".join(formatted_lines)

    @staticmethod
    def _format_summarize(line: str) -> str:
        """Format a summarize statement with multiple aggregations."""
        # For now, keep on single line if not too long
        if len(line) < 100:
            return line

        # Split into parts
        match = re.match(r"\| summarize (.+) by (.+)", line)
        if match:
            aggs = match.group(1)
            by_clause = match.group(2)

            # Split aggregations
            agg_parts = [a.strip() for a in aggs.split(",")]

            # Format with indentation
            formatted = "| summarize\n"
            formatted += "    " + ",\n    ".join(agg_parts)
            formatted += f"\n  by {by_clause}"
            return formatted

        return line
