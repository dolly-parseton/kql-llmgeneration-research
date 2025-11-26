"""
Resource loader for KQL training data generation.

Loads primitives, composition rules, and semantic schemas from the
primitives-framework directory.
"""

import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field


@dataclass
class Primitive:
    """Represents a KQL primitive (atomic pattern)."""
    primitive_id: str
    operator: str
    description: str
    kql_template: Optional[str] = None
    kql_fragment: Optional[str] = None  # For summarize aggregations
    input_requirements: Dict[str, Any] = field(default_factory=dict)
    output_schema: Dict[str, Any] = field(default_factory=dict)  # Output column definitions
    tags: List[str] = field(default_factory=list)
    complexity: str = "simple"
    scalar_functions: List[str] = field(default_factory=list)
    aggregation_functions: List[str] = field(default_factory=list)

    @property
    def template(self) -> str:
        """Get the KQL template or fragment."""
        return self.kql_template or self.kql_fragment or ""

    @property
    def is_aggregation(self) -> bool:
        """Check if this is a summarize aggregation primitive."""
        return self.kql_fragment is not None and self.operator == "summarize"

    @property
    def output_columns(self) -> List[Dict[str, Any]]:
        """Get new columns created by this primitive."""
        return self.output_schema.get("new_columns", [])


@dataclass
class CompositionPattern:
    """Represents a composition rule (how primitives combine)."""
    composition_id: str
    description: str
    pattern_type: str
    primitives_used: List[Dict[str, Any]]
    template: str
    constraints: Dict[str, Any] = field(default_factory=dict)
    examples: List[Dict[str, Any]] = field(default_factory=list)
    complexity: str = "simple"
    frequency: str = "common"
    tags: List[str] = field(default_factory=list)


@dataclass
class Dimension:
    """Represents a column dimension from a semantic schema."""
    column: str
    type: str
    pattern: str
    cardinality: str
    role: str
    description: str


@dataclass
class SemanticSchema:
    """Represents a table's semantic schema."""
    table: str
    description: str
    csl_schema: str
    normalization_required: bool
    primary_timestamp: str
    dimensions: List[Dimension]
    semantic_values: Dict[str, Any]
    semantic_concepts: Dict[str, Any]
    column_groups: Dict[str, List[str]]
    dynamic_columns: Dict[str, Any]

    def get_columns_by_type(self, col_type: str) -> List[Dimension]:
        """Get all dimensions matching the given type."""
        return [d for d in self.dimensions if d.type == col_type]

    def get_columns_by_role(self, role: str) -> List[Dimension]:
        """Get all dimensions matching the given role."""
        return [d for d in self.dimensions if d.role == role]

    def get_columns_by_types(self, types: List[str]) -> List[Dimension]:
        """Get all dimensions matching any of the given types."""
        return [d for d in self.dimensions if d.type in types]


class ResourceLoader:
    """Loads all resources needed for query generation."""

    def __init__(self, framework_path: Optional[Path] = None):
        """
        Initialize the resource loader.

        Args:
            framework_path: Path to primitives-framework directory.
                          If None, attempts to find it relative to this file.
        """
        if framework_path is None:
            # Try to find primitives-framework relative to kql-training-data
            # loader.py -> generator/ -> kql_training_data/ -> kql-training-data/ -> KQL-TrainingData/
            current = Path(__file__).resolve()
            root = current.parent.parent.parent.parent  # KQL-TrainingData
            framework_path = root / "primitives-framework"

        self.framework_path = Path(framework_path)
        self._primitives: Dict[str, Primitive] = {}
        self._compositions: Dict[str, CompositionPattern] = {}
        self._schemas: Dict[str, SemanticSchema] = {}
        self._value_patterns: Dict[str, Any] = {}
        self._loaded = False

    def load_all(self) -> None:
        """Load all resources."""
        self._load_primitives()
        self._load_compositions()
        self._load_schemas()
        self._load_value_patterns()
        self._loaded = True

    def _load_primitives(self) -> None:
        """Load primitives from JSON files (Tier 1 and Tier 2)."""
        primitives_dir = self.framework_path / "primitives"

        # Load both Tier 1 (core) and Tier 2 (extended) primitives
        for prim_file in primitives_dir.glob("tier*.json"):
            with open(prim_file, "r") as f:
                data = json.load(f)

            for prim_data in data.get("primitives", []):
                primitive = Primitive(
                    primitive_id=prim_data["primitive_id"],
                    operator=prim_data["operator"],
                    description=prim_data.get("description", ""),
                    kql_template=prim_data.get("kql_template"),
                    kql_fragment=prim_data.get("kql_fragment"),
                    input_requirements=prim_data.get("input_requirements", {}),
                    output_schema=prim_data.get("output_schema", {}),
                    tags=prim_data.get("tags", []),
                    complexity=prim_data.get("complexity", "simple"),
                    scalar_functions=prim_data.get("scalar_functions", []),
                    aggregation_functions=prim_data.get("aggregation_functions", [])
                )
                self._primitives[primitive.primitive_id] = primitive

    def _load_compositions(self) -> None:
        """Load composition rules from JSON files."""
        compositions_dir = self.framework_path / "compositions"

        for comp_file in compositions_dir.glob("*-composition-rules.json"):
            with open(comp_file, "r") as f:
                data = json.load(f)

            for comp_data in data.get("compositions", []):
                composition = CompositionPattern(
                    composition_id=comp_data["composition_id"],
                    description=comp_data.get("description", ""),
                    pattern_type=comp_data.get("pattern_type", "sequential"),
                    primitives_used=comp_data.get("primitives_used", []),
                    template=comp_data.get("template", ""),
                    constraints=comp_data.get("constraints", {}),
                    examples=comp_data.get("examples", []),
                    complexity=comp_data.get("complexity", "simple"),
                    frequency=comp_data.get("frequency", "common"),
                    tags=comp_data.get("tags", [])
                )
                self._compositions[composition.composition_id] = composition

    def _load_schemas(self) -> None:
        """Load semantic schemas from JSON files."""
        schemas_dir = self.framework_path / "schemas" / "semantic"

        for schema_file in schemas_dir.glob("*.json"):
            # Skip template file
            if "template" in schema_file.name:
                continue

            with open(schema_file, "r") as f:
                data = json.load(f)

            # Skip if not a table schema (e.g., template)
            if "table" not in data:
                continue

            # Parse dimensions
            dimensions = []
            for dim_data in data.get("dimensions", []):
                dimensions.append(Dimension(
                    column=dim_data["column"],
                    type=dim_data["type"],
                    pattern=dim_data.get("pattern", "string"),
                    cardinality=dim_data.get("cardinality", "medium"),
                    role=dim_data.get("role", "category"),
                    description=dim_data.get("description", "")
                ))

            # Get temporal info
            temporal = data.get("temporal", {})

            schema = SemanticSchema(
                table=data["table"],
                description=data.get("description", ""),
                csl_schema=data.get("csl_schema", ""),
                normalization_required=temporal.get("normalization_required", False),
                primary_timestamp=temporal.get("primary_timestamp", "TimeGenerated"),
                dimensions=dimensions,
                semantic_values=data.get("semantic_values", {}),
                semantic_concepts=data.get("semantic_concepts", {}),
                column_groups=data.get("column_groups", {}),
                dynamic_columns=data.get("dynamic_columns", {})
            )
            self._schemas[schema.table] = schema

    def _load_value_patterns(self) -> None:
        """Load universal value patterns from config file."""
        config_path = self.framework_path / "config" / "value_patterns.json"
        if config_path.exists():
            with open(config_path, "r") as f:
                self._value_patterns = json.load(f)

    @property
    def primitives(self) -> Dict[str, Primitive]:
        """Get all loaded primitives."""
        if not self._loaded:
            self.load_all()
        return self._primitives

    @property
    def compositions(self) -> Dict[str, CompositionPattern]:
        """Get all loaded composition patterns."""
        if not self._loaded:
            self.load_all()
        return self._compositions

    @property
    def schemas(self) -> Dict[str, SemanticSchema]:
        """Get all loaded semantic schemas."""
        if not self._loaded:
            self.load_all()
        return self._schemas

    @property
    def value_patterns(self) -> Dict[str, Any]:
        """Get loaded value patterns config."""
        if not self._loaded:
            self.load_all()
        return self._value_patterns

    def get_primitive(self, primitive_id: str) -> Optional[Primitive]:
        """Get a specific primitive by ID."""
        return self.primitives.get(primitive_id)

    def get_composition(self, composition_id: str) -> Optional[CompositionPattern]:
        """Get a specific composition pattern by ID."""
        return self.compositions.get(composition_id)

    def get_schema(self, table: str) -> Optional[SemanticSchema]:
        """Get a specific semantic schema by table name."""
        return self.schemas.get(table)

    def get_primitives_by_operator(self, operator: str) -> List[Primitive]:
        """Get all primitives for a given operator (where, extend, summarize, etc.)."""
        return [p for p in self.primitives.values() if p.operator == operator]

    def get_primitives_matching_pattern(self, pattern: str) -> List[Primitive]:
        """
        Get primitives matching a pattern like 'where.*' or 'summarize.*'.

        Supports:
        - 'where.*' - all where primitives
        - 'where.temporal.*' - all temporal where primitives
        - 'sort|top' - primitives with operator sort or top
        """
        if "|" in pattern:
            # Multiple operators
            operators = pattern.split("|")
            return [p for p in self.primitives.values() if p.operator in operators]

        if pattern.endswith(".*"):
            prefix = pattern[:-2]  # Remove '.*'
            if "." in prefix:
                # Pattern like 'where.temporal.*'
                return [p for p in self.primitives.values()
                       if p.primitive_id.startswith(prefix)]
            else:
                # Pattern like 'where.*'
                return [p for p in self.primitives.values()
                       if p.operator == prefix]

        # Exact match
        if pattern in self._primitives:
            return [self._primitives[pattern]]

        return []

    def get_csl_schema_path(self, table: str) -> Optional[Path]:
        """Get the path to the CSL schema file for a table."""
        schema = self.get_schema(table)
        if schema and schema.csl_schema:
            csl_path = self.framework_path / "schemas" / schema.csl_schema
            if csl_path.exists():
                return csl_path
        return None

    def get_all_csl_schemas_dir(self) -> Path:
        """Get the directory containing all CSL schema files."""
        return self.framework_path / "schemas" / "csl"
