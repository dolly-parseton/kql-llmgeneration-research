"""
Primitive binder for KQL training data generation.

Binds primitives to semantic schema columns and values,
creating concrete slot bindings for query assembly.
"""

import random
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field

from .loader import (
    Primitive,
    CompositionPattern,
    SemanticSchema,
    Dimension,
    ResourceLoader
)


@dataclass
class BoundPrimitive:
    """A primitive with concrete slot bindings."""
    primitive: Primitive
    bindings: Dict[str, Any]
    description: str = ""

    def get_binding(self, slot: str) -> Any:
        """Get a specific binding value."""
        return self.bindings.get(slot)


@dataclass
class BoundComposition:
    """A composition pattern with bound primitives."""
    composition: CompositionPattern
    schema: SemanticSchema
    bound_primitives: List[BoundPrimitive]
    prepend_normalization: bool = False

    @property
    def all_primitives_used(self) -> List[str]:
        """Get list of all primitive IDs used."""
        return [bp.primitive.primitive_id for bp in self.bound_primitives]


class PrimitiveBinder:
    """Binds primitives to schema columns and values."""

    # Common time durations for temporal primitives
    TIME_DURATIONS = ["1h", "4h", "8h", "24h", "7d", "14d", "30d"]

    # Common thresholds for numeric comparisons
    THRESHOLDS = [0, 1, 3, 5, 10, 50, 100]

    # Common bin sizes for temporal binning
    BIN_SIZES = ["5m", "15m", "1h", "4h", "1d"]

    def __init__(self, loader: ResourceLoader):
        """
        Initialize the binder.

        Args:
            loader: ResourceLoader with primitives and schemas loaded.
        """
        self.loader = loader

    def bind_composition(
        self,
        composition: CompositionPattern,
        schema: SemanticSchema
    ) -> Optional[BoundComposition]:
        """
        Bind a composition pattern to a schema.

        Args:
            composition: The composition pattern to bind.
            schema: The semantic schema to bind against.

        Returns:
            BoundComposition if successful, None if binding failed.
        """
        bound_primitives = []

        for prim_spec in composition.primitives_used:
            primitive_type = prim_spec.get("primitive_type", "")
            cardinality = prim_spec.get("cardinality", "one")
            optional = prim_spec.get("optional", False)

            # Get matching primitives
            matching = self.loader.get_primitives_matching_pattern(primitive_type)
            if not matching:
                if optional:
                    continue
                return None  # Required primitive type not available

            # Determine how many primitives to use
            count = self._determine_count(cardinality)

            for _ in range(count):
                # Select a primitive
                primitive = random.choice(matching)

                # Bind it to the schema
                bound = self._bind_primitive(primitive, schema, bound_primitives)
                if bound:
                    bound_primitives.append(bound)
                elif not optional:
                    return None  # Failed to bind required primitive

        if not bound_primitives:
            return None

        return BoundComposition(
            composition=composition,
            schema=schema,
            bound_primitives=bound_primitives,
            prepend_normalization=schema.normalization_required
        )

    def _determine_count(self, cardinality: str) -> int:
        """Determine how many primitives to use based on cardinality."""
        if cardinality == "one":
            return 1
        elif cardinality == "zero_or_more":
            return random.choice([0, 1, 2])
        elif cardinality == "one_or_more":
            return random.choice([1, 2, 3])
        else:
            return 1

    def _bind_primitive(
        self,
        primitive: Primitive,
        schema: SemanticSchema,
        already_bound: List[BoundPrimitive]
    ) -> Optional[BoundPrimitive]:
        """
        Bind a single primitive to schema columns/values.

        Args:
            primitive: The primitive to bind.
            schema: The semantic schema.
            already_bound: Previously bound primitives (for context).

        Returns:
            BoundPrimitive if successful, None if binding failed.
        """
        bindings: Dict[str, Any] = {}
        requirements = primitive.input_requirements

        # Bind required columns
        for col_req in requirements.get("required_columns", []):
            slot = col_req.get("slot", "col")
            types = col_req.get("types", ["string"])
            cardinality = col_req.get("cardinality", "single")

            # Find matching columns in schema
            matching_dims = schema.get_columns_by_types(types)

            # Handle "any" type
            if "any" in types:
                matching_dims = schema.dimensions

            # Handle datetime type - use primary_timestamp if no datetime dimensions
            if "datetime" in types and not matching_dims:
                # Create a synthetic dimension for the primary timestamp
                if schema.primary_timestamp:
                    bindings[slot] = schema.primary_timestamp
                    continue

            if not matching_dims:
                return None

            if cardinality == "multiple":
                # Select multiple columns
                count = min(random.randint(2, 4), len(matching_dims))
                selected = random.sample(matching_dims, count)
                bindings[slot] = [d.column for d in selected]
            else:
                # Select single column
                selected = random.choice(matching_dims)
                bindings[slot] = selected.column

        # Bind required values
        for val_req in requirements.get("required_values", []):
            slot = val_req.get("slot", "value")
            val_type = val_req.get("type", "string")
            examples = val_req.get("examples", [])

            value = self._generate_value(
                slot, val_type, examples, schema, bindings, already_bound
            )
            if value is None:
                return None
            bindings[slot] = value

        # Bind output columns from output_schema (Tier 2 primitives)
        for out_col in primitive.output_columns:
            slot = out_col.get("slot", "result_col")
            if slot not in bindings:
                # Generate a meaningful result column name
                col_type = out_col.get("type", "string")
                source_col = bindings.get("source_col", bindings.get("col", ""))
                bindings[slot] = self._generate_result_column_name(
                    primitive, source_col, slot
                )

        # For aggregation primitives, ensure we have result_col and group_col
        if primitive.is_aggregation:
            if "result_col" not in bindings:
                # Generate a result column name
                measure_col = bindings.get("measure_col", "")
                if measure_col and measure_col != schema.primary_timestamp:
                    bindings["result_col"] = f"Total{measure_col}" if "count" not in primitive.primitive_id else f"{measure_col}Count"
                else:
                    bindings["result_col"] = "EventCount" if "count" in primitive.primitive_id else "Result"

            if "group_col" not in bindings:
                # Pick a grouping column from dimensions (prefer primary_identity)
                # Exclude timestamp columns from grouping
                group_dims = schema.get_columns_by_role("primary_identity")
                if not group_dims:
                    group_dims = [d for d in schema.dimensions
                                  if d.cardinality in ["high", "medium"]
                                  and d.column != schema.primary_timestamp]
                if group_dims:
                    bindings["group_col"] = random.choice(group_dims).column

        # Generate description
        description = self._generate_binding_description(primitive, bindings, schema)

        return BoundPrimitive(
            primitive=primitive,
            bindings=bindings,
            description=description
        )

    def _generate_value(
        self,
        slot: str,
        val_type: str,
        examples: List[Any],
        schema: SemanticSchema,
        current_bindings: Dict[str, Any],
        already_bound: List[BoundPrimitive]
    ) -> Any:
        """Generate a value for a slot binding."""

        # First, try to get semantic values based on the bound column
        col_name = current_bindings.get("col") or current_bindings.get("source_col")
        semantic_value = self._get_semantic_value_for_column(col_name, schema, val_type)
        if semantic_value is not None:
            return semantic_value

        # Handle different value types
        if val_type == "timespan":
            return random.choice(examples if examples else self.TIME_DURATIONS)

        elif val_type == "numeric":
            if examples:
                return random.choice(examples)
            return random.choice(self.THRESHOLDS)

        elif val_type == "int":
            # Integer values (e.g., capture groups, indices)
            if examples:
                return random.choice(examples)
            return 1  # Default to 1 for capture groups, etc.

        elif val_type == "string":
            # Use examples if provided (e.g., for delimiters)
            if examples:
                return random.choice(examples)
            # Otherwise generate contextually appropriate string
            return self._generate_string_value(slot, schema, col_name)

        elif val_type == "array":
            # Generate array using semantic values if available
            return self._generate_array_value(slot, schema, current_bindings)

        elif val_type == "identifier":
            # Generate a result column name
            return self._generate_identifier(slot, current_bindings)

        elif val_type == "kql_fragment":
            # Generate a simple condition
            return self._generate_kql_fragment(slot, schema, current_bindings)

        elif val_type == "object":
            # For rename mappings, etc.
            return self._generate_object_value(slot, schema)

        # Default: use examples or return None
        if examples:
            return random.choice(examples)
        return None

    def _get_semantic_value_for_column(
        self,
        col_name: Optional[str],
        schema: SemanticSchema,
        val_type: str
    ) -> Any:
        """Get a semantically appropriate value for a column."""
        if not col_name or col_name not in schema.semantic_values:
            return None

        sem_val = schema.semantic_values[col_name]
        known_values = sem_val.get("known_values", {})

        if not known_values:
            return None

        # Return a single value or list based on type
        if val_type == "array":
            # Return 2-3 known values for array types
            keys = list(known_values.keys())
            count = min(random.randint(2, 3), len(keys))
            return random.sample(keys, count)
        else:
            # Return single known value
            return random.choice(list(known_values.keys()))

    def _generate_string_value(
        self,
        slot: str,
        schema: SemanticSchema,
        col_name: Optional[str] = None
    ) -> str:
        """Generate a plausible string value based on slot name, column, and schema."""

        # If we have a column name, try to generate contextually appropriate value
        if col_name:
            # Check for semantic values first (from schema)
            if col_name in schema.semantic_values:
                sem_val = schema.semantic_values[col_name]
                known_values = sem_val.get("known_values", {})
                if known_values:
                    return random.choice(list(known_values.keys()))

            # Generate based on column patterns from dimensions
            for dim in schema.dimensions:
                if dim.column == col_name:
                    return self._generate_value_for_pattern(dim.pattern)

        # Generate based on slot name using config
        patterns = self.loader.value_patterns.get("patterns", {})
        search_terms = self.loader.value_patterns.get("search_terms", {})

        if slot in ["substring", "prefix", "suffix"]:
            terms = search_terms.get("security", ["admin", "system", "service"])
            return random.choice(terms)

        if slot == "value":
            # Fallback - should rarely reach here if schema is complete
            return "value"

        if slot == "pattern":
            # Regex patterns from config
            regex_patterns = self.loader.value_patterns.get("regex_patterns", {})
            examples = regex_patterns.get("examples", [])
            if examples:
                pattern_obj = random.choice(examples)
                pattern_str = pattern_obj.get("pattern", r"(\d+)")
                return f"@'{pattern_str}'"
            return r"@'(\d+)'"

        if slot == "delimiter":
            delimiters = self.loader.value_patterns.get("delimiters", {})
            examples = delimiters.get("examples", [",", ";", "|", "/", " "])
            return random.choice(examples)

        return "value"

    def _generate_value_for_pattern(self, pattern: str) -> str:
        """Generate a value matching the column's pattern type using config."""
        patterns = self.loader.value_patterns.get("patterns", {})

        if pattern == "upn":
            upn_config = patterns.get("upn", {})
            domains = upn_config.get("domains", ["contoso.com"])
            users = upn_config.get("users", ["admin"])
            return f"{random.choice(users)}@{random.choice(domains)}"

        elif pattern == "email":
            email_config = patterns.get("email", {})
            domains = email_config.get("domains", ["contoso.com"])
            users = email_config.get("users", ["admin"])
            return f"{random.choice(users)}@{random.choice(domains)}"

        elif pattern == "ipv4":
            ip_config = patterns.get("ipv4", {})
            # Mix public and private examples
            examples = ip_config.get("examples", []) + ip_config.get("private_examples", [])
            if examples:
                return random.choice(examples)
            return "192.0.2.1"

        elif pattern == "guid":
            guid_config = patterns.get("guid", {})
            prefixes = guid_config.get("prefixes", ["550e8400-"])
            return random.choice(prefixes)

        elif pattern == "fqdn":
            fqdn_config = patterns.get("fqdn", {})
            examples = fqdn_config.get("examples", ["server01.contoso.com"])
            return random.choice(examples)

        elif pattern == "url":
            url_config = patterns.get("url", {})
            examples = url_config.get("examples", ["https://login.microsoftonline.com"])
            return random.choice(examples)

        elif pattern == "path":
            path_config = patterns.get("path", {})
            # Mix windows and linux paths
            examples = path_config.get("windows", []) + path_config.get("linux", [])
            if examples:
                return random.choice(examples)
            return "C:\\Windows\\System32"

        # Default fallback
        return "value"

    def _generate_array_value(
        self,
        slot: str,
        schema: SemanticSchema,
        current_bindings: Dict[str, Any]
    ) -> List[Any]:
        """Generate an array of plausible values from schema semantic_values."""
        col_name = current_bindings.get("col") or current_bindings.get("source_col")

        # Check semantic values for known values (from schema)
        if col_name and col_name in schema.semantic_values:
            sem_val = schema.semantic_values[col_name]
            known_values = list(sem_val.get("known_values", {}).keys())
            if known_values:
                count = min(random.randint(2, 3), len(known_values))
                return random.sample(known_values, count)

        # Generate based on column pattern from dimensions
        if col_name:
            for dim in schema.dimensions:
                if dim.column == col_name:
                    return self._generate_array_for_pattern(dim.pattern)

        # Fallback using search_terms from config
        search_terms = self.loader.value_patterns.get("search_terms", {})
        terms = search_terms.get("security", ["value1", "value2", "value3"])
        count = min(random.randint(2, 3), len(terms))
        return random.sample(terms, count)

    def _generate_array_for_pattern(self, pattern: str) -> List[str]:
        """Generate array values matching the column's pattern type using config."""
        patterns = self.loader.value_patterns.get("patterns", {})
        count = random.randint(2, 3)

        if pattern == "upn":
            upn_config = patterns.get("upn", {})
            domains = upn_config.get("domains", ["contoso.com"])
            users = upn_config.get("users", ["admin", "user1", "service"])
            # Generate unique UPN combinations
            result = []
            for user in random.sample(users, min(count, len(users))):
                result.append(f"{user}@{random.choice(domains)}")
            return result

        elif pattern == "email":
            email_config = patterns.get("email", {})
            domains = email_config.get("domains", ["contoso.com"])
            users = email_config.get("users", ["admin", "support", "security"])
            result = []
            for user in random.sample(users, min(count, len(users))):
                result.append(f"{user}@{random.choice(domains)}")
            return result

        elif pattern == "ipv4":
            ip_config = patterns.get("ipv4", {})
            examples = ip_config.get("examples", []) + ip_config.get("private_examples", [])
            if examples:
                return random.sample(examples, min(count, len(examples)))
            return ["192.0.2.1", "198.51.100.25"]

        elif pattern == "fqdn":
            fqdn_config = patterns.get("fqdn", {})
            examples = fqdn_config.get("examples", ["server01.contoso.com"])
            return random.sample(examples, min(count, len(examples)))

        elif pattern == "guid":
            guid_config = patterns.get("guid", {})
            examples = guid_config.get("examples", [])
            if examples:
                return random.sample(examples, min(count, len(examples)))
            return ["550e8400-e29b-41d4-a716-446655440000", "6ba7b810-9dad-11d1-80b4-00c04fd430c8"]

        elif pattern == "url":
            url_config = patterns.get("url", {})
            examples = url_config.get("examples", ["https://login.microsoftonline.com"])
            return random.sample(examples, min(count, len(examples)))

        elif pattern == "path":
            path_config = patterns.get("path", {})
            examples = path_config.get("windows", []) + path_config.get("linux", [])
            if examples:
                return random.sample(examples, min(count, len(examples)))
            return ["C:\\Windows\\System32", "/var/log"]

        elif pattern == "hostname":
            hostname_config = patterns.get("hostname", {})
            examples = hostname_config.get("examples", ["WORKSTATION01", "SERVER02"])
            return random.sample(examples, min(count, len(examples)))

        # Default fallback
        search_terms = self.loader.value_patterns.get("search_terms", {})
        terms = search_terms.get("security", ["value1", "value2", "value3"])
        return random.sample(terms, min(count, len(terms)))

    def _generate_identifier(
        self,
        slot: str,
        current_bindings: Dict[str, Any]
    ) -> str:
        """Generate a result column identifier."""
        # Common result column names based on slot
        if slot == "result_col":
            # Try to derive from measure column
            measure_col = current_bindings.get("measure_col")
            if measure_col:
                return f"Total{measure_col}"

            # Common aggregate result names
            names = ["Count", "Total", "EventCount", "UniqueCount", "MaxTime", "MinTime"]
            return random.choice(names)

        return "Result"

    def _generate_kql_fragment(
        self,
        slot: str,
        schema: SemanticSchema,
        current_bindings: Dict[str, Any]
    ) -> str:
        """Generate a simple KQL condition fragment."""
        # Get a column for the condition
        dims = schema.dimensions
        if not dims:
            return "true"

        dim = random.choice(dims)

        if dim.type in ["int", "long", "real"]:
            return f"{dim.column} > 0"
        elif dim.type == "string":
            return f'isnotempty({dim.column})'
        else:
            return f'{dim.column} == "{dim.column}_value"'

    def _generate_object_value(
        self,
        slot: str,
        schema: SemanticSchema
    ) -> Dict[str, str]:
        """Generate an object value (e.g., rename mappings)."""
        if slot == "rename_mappings":
            # Create a few column renames
            dims = random.sample(schema.dimensions, min(3, len(schema.dimensions)))
            return {f"New{d.column}": d.column for d in dims}

        return {}

    def _generate_result_column_name(
        self,
        primitive: Primitive,
        source_col: str,
        slot: str
    ) -> str:
        """Generate a meaningful result column name based on primitive and source."""
        prim_id = primitive.primitive_id

        # Generate based on primitive type
        if "extract" in prim_id:
            return f"Extracted{source_col}" if source_col else "ExtractedValue"
        elif "parse_json" in prim_id:
            return f"Parsed{source_col}" if source_col else "ParsedJson"
        elif "split" in prim_id:
            return f"{source_col}Parts" if source_col else "SplitParts"
        elif "tostring" in prim_id:
            return f"{source_col}Str" if source_col else "StringValue"
        elif "tolower" in prim_id:
            return f"{source_col}Lower" if source_col else "LowerValue"
        elif "toupper" in prim_id:
            return f"{source_col}Upper" if source_col else "UpperValue"
        elif "substring" in prim_id:
            return f"{source_col}Sub" if source_col else "Substring"
        elif "trim" in prim_id:
            return f"{source_col}Trimmed" if source_col else "TrimmedValue"
        elif "replace" in prim_id:
            return f"{source_col}Replaced" if source_col else "ReplacedValue"
        elif "strcat" in prim_id:
            return "ConcatenatedValue"

        # Default
        return f"Result{source_col}" if source_col else "Result"

    def _generate_binding_description(
        self,
        primitive: Primitive,
        bindings: Dict[str, Any],
        schema: SemanticSchema
    ) -> str:
        """Generate a human-readable description of the binding."""
        parts = [primitive.description]

        # Add context from bindings
        if "time_col" in bindings and "duration" in bindings:
            parts.append(f"using {bindings['time_col']} within {bindings['duration']}")
        elif "col" in bindings:
            parts.append(f"on column {bindings['col']}")
        elif "measure_col" in bindings:
            parts.append(f"measuring {bindings['measure_col']}")

        return " ".join(parts)

    def select_primitives_for_composition(
        self,
        composition: CompositionPattern,
        schema: SemanticSchema
    ) -> List[Tuple[Primitive, int]]:
        """
        Select concrete primitives for each slot in a composition.

        Returns list of (primitive, order) tuples.
        """
        selected = []

        for prim_spec in composition.primitives_used:
            primitive_type = prim_spec.get("primitive_type", "")
            order = prim_spec.get("order", 0)
            cardinality = prim_spec.get("cardinality", "one")
            optional = prim_spec.get("optional", False)

            matching = self.loader.get_primitives_matching_pattern(primitive_type)
            if not matching:
                if not optional:
                    return []  # Can't satisfy this composition
                continue

            count = self._determine_count(cardinality)
            for _ in range(count):
                primitive = random.choice(matching)
                selected.append((primitive, order))

        # Sort by order
        selected.sort(key=lambda x: x[1])
        return selected
