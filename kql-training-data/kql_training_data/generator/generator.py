"""
Main query generator orchestrator for KQL training data.

Coordinates loading resources, binding primitives, assembling queries,
validating syntax, and generating instructions.
"""

import json
import random
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict

from .loader import ResourceLoader, SemanticSchema, CompositionPattern
from .binder import PrimitiveBinder, BoundComposition
from .assembler import QueryAssembler, AssembledQuery
from .instructor import InstructionGenerator, GeneratedInstruction


@dataclass
class GeneratedTrainingExample:
    """A complete training example with query and instruction."""
    instruction: str
    query: str
    primitives_used: List[str]
    composition_pattern: str
    table: str
    instruction_style: str
    validation: Dict[str, Any]
    generation_metadata: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return asdict(self)


class QueryGenerator:
    """
    Main orchestrator for generating KQL training data.

    Coordinates the full pipeline:
    1. Load resources (primitives, compositions, schemas)
    2. Select random schema and composition
    3. Bind primitives to schema
    4. Assemble KQL query
    5. Validate query
    6. Generate instruction via LLM
    7. Output training example
    """

    def __init__(
        self,
        framework_path: Optional[Path] = None,
        llm_base_url: str = "http://localhost:1234",
        llm_timeout: int = 120,
        max_validation_retries: int = 3
    ):
        """
        Initialize the generator.

        Args:
            framework_path: Path to primitives-framework directory.
            llm_base_url: Base URL for LMStudio API.
            llm_timeout: Timeout for LLM requests.
            max_validation_retries: Max retries for invalid queries.
        """
        self.loader = ResourceLoader(framework_path)
        self.binder = PrimitiveBinder(self.loader)
        self.assembler = QueryAssembler()
        self.instructor = InstructionGenerator(llm_base_url, llm_timeout)
        self.validator = None  # Lazy loaded
        self.max_validation_retries = max_validation_retries

        # Track run metadata
        self.run_start_time: Optional[datetime] = None
        self.stats = {
            "attempted": 0,
            "generated": 0,
            "validation_failures": 0,
            "instruction_failures": 0,
            "binding_failures": 0
        }

    def _ensure_validator(self) -> None:
        """Lazy load the validator."""
        if self.validator is None:
            from ..validator_subprocess import QueryValidator
            try:
                self.validator = QueryValidator()
            except FileNotFoundError as e:
                print(f"Warning: Validator not available: {e}")
                print("Queries will not be validated.")
                self.validator = None

    def _get_schemas_with_csl(self, schema_dir: Path) -> Dict[str, SemanticSchema]:
        """Get only schemas that have corresponding CSL files for validation."""
        valid_schemas = {}

        if not schema_dir or not schema_dir.exists():
            return self.loader.schemas  # Fall back to all schemas if no CSL dir

        # Get available CSL file names (without extension, lowercase)
        csl_files = {f.stem.lower() for f in schema_dir.glob("*.csl")}

        for table, schema in self.loader.schemas.items():
            # Check if CSL file exists for this table
            if table.lower() in csl_files:
                valid_schemas[table] = schema

        return valid_schemas

    def generate_examples(
        self,
        count: int = 10,
        output_dir: Optional[Path] = None,
        schema_dir: Optional[Path] = None
    ) -> List[GeneratedTrainingExample]:
        """
        Generate training examples.

        Args:
            count: Number of examples to generate.
            output_dir: Directory to write output files.
            schema_dir: Directory containing CSL schema files for validation.

        Returns:
            List of generated training examples.
        """
        self._ensure_validator()
        self.run_start_time = datetime.now()
        self.stats = {
            "attempted": 0,
            "generated": 0,
            "validation_failures": 0,
            "instruction_failures": 0,
            "binding_failures": 0
        }

        # Ensure resources are loaded
        self.loader.load_all()

        # Use schema directory from loader if not provided
        if schema_dir is None:
            schema_dir = self.loader.get_all_csl_schemas_dir()

        # Filter schemas to only those with CSL schema files available
        self._valid_schemas = self._get_schemas_with_csl(schema_dir)
        if not self._valid_schemas:
            print("ERROR: No schemas with CSL files found. Cannot validate queries.")
            return []

        examples = []
        attempts = 0
        max_attempts = count * 5  # Allow some buffer for failures

        print(f"Generating {count} training examples...")
        print(f"Schemas with CSL validation: {list(self._valid_schemas.keys())}")
        print(f"Available compositions: {list(self.loader.compositions.keys())}")
        print()

        while len(examples) < count and attempts < max_attempts:
            attempts += 1
            self.stats["attempted"] += 1

            example = self._generate_single_example(schema_dir)
            if example:
                examples.append(example)
                self.stats["generated"] += 1
                print(f"  [{len(examples)}/{count}] Generated: {example.table} / {example.composition_pattern}")

        # Write output if directory specified
        if output_dir:
            self._write_output(examples, output_dir)

        # Print summary
        self._print_summary(count)

        return examples

    def _generate_single_example(
        self,
        schema_dir: Optional[Path]
    ) -> Optional[GeneratedTrainingExample]:
        """Generate a single training example."""
        # Select random schema from valid schemas (those with CSL files)
        schema = random.choice(list(self._valid_schemas.values()))

        # Find compositions that can work with this schema by testing binding
        # (Cache this per schema in future for performance)
        working_compositions = []
        for comp in self.loader.compositions.values():
            bound = self.binder.bind_composition(comp, schema)
            if bound:
                working_compositions.append(comp)

        if not working_compositions:
            self.stats["binding_failures"] += 1
            return None

        composition = random.choice(working_compositions)

        # Try to bind and generate with retries
        for retry in range(self.max_validation_retries):
            # Bind primitives to schema
            bound = self.binder.bind_composition(composition, schema)
            if not bound:
                self.stats["binding_failures"] += 1
                continue

            # Assemble query for validation (skip normalization since CSL schemas are Log Analytics format)
            assembled_for_validation = self.assembler.assemble(bound, skip_normalization=True)

            # Validate query
            validation_result = self._validate_query(assembled_for_validation.query, schema_dir)

            if validation_result.get("isValid", False):
                # Assemble final query with normalization if needed
                assembled = self.assembler.assemble(bound, skip_normalization=False)

                # Generate instruction
                instruction = self.instructor.generate(assembled, schema)
                if not instruction:
                    self.stats["instruction_failures"] += 1
                    continue

                # Build complete example
                return GeneratedTrainingExample(
                    instruction=instruction.instruction,
                    query=assembled.query,
                    primitives_used=assembled.primitives_used,
                    composition_pattern=assembled.composition_pattern,
                    table=assembled.table,
                    instruction_style=instruction.style,
                    validation=validation_result,
                    generation_metadata={
                        "timestamp": datetime.now().isoformat(),
                        "retry_count": retry,
                        "normalization_applied": bound.prepend_normalization
                    }
                )
            else:
                self.stats["validation_failures"] += 1
                # Log validation issues for debugging
                if retry == 0:  # Only log on first try
                    diagnostics = validation_result.get("diagnostics", [])
                    if diagnostics:
                        print(f"    Validation failed: {diagnostics[0].get('message', 'Unknown error')}")

        return None

    def _validate_query(
        self,
        query: str,
        schema_dir: Optional[Path]
    ) -> Dict[str, Any]:
        """Validate a query using the KQL validator."""
        if self.validator is None:
            # Return a mock "valid" result if validator unavailable
            return {
                "isValid": True,
                "query": query,
                "diagnostics": [],
                "metadata": {
                    "hasSyntaxErrors": False,
                    "hasSemanticErrors": False,
                    "withSemantics": False,
                    "validatorUnavailable": True
                }
            }

        # Use semantic validation with schema directory
        with_semantics = schema_dir is not None and schema_dir.exists()

        return self.validator.validate_query(
            query,
            with_semantics=with_semantics,
            schema_dir=str(schema_dir) if with_semantics else None
        )

    def _write_output(
        self,
        examples: List[GeneratedTrainingExample],
        output_dir: Path
    ) -> None:
        """Write examples to output directory."""
        # Create timestamped output directory
        timestamp = self.run_start_time.strftime("%Y-%m-%d/%H-%M-%S")
        full_output_dir = output_dir / timestamp
        full_output_dir.mkdir(parents=True, exist_ok=True)

        # Write individual examples
        for i, example in enumerate(examples):
            example_file = full_output_dir / f"example_{i+1:04d}.json"
            with open(example_file, "w") as f:
                json.dump(example.to_dict(), f, indent=2)

        # Write combined file
        combined_file = full_output_dir / "all_examples.json"
        with open(combined_file, "w") as f:
            json.dump(
                {
                    "generated_at": self.run_start_time.isoformat(),
                    "count": len(examples),
                    "stats": self.stats,
                    "examples": [e.to_dict() for e in examples]
                },
                f,
                indent=2
            )

        # Write summary
        summary_file = full_output_dir / "summary.md"
        with open(summary_file, "w") as f:
            f.write(self._generate_summary_markdown(examples))

        print(f"\nOutput written to: {full_output_dir}")

    def _generate_summary_markdown(
        self,
        examples: List[GeneratedTrainingExample]
    ) -> str:
        """Generate a markdown summary of the generation run."""
        lines = [
            "# KQL Training Data Generation Summary",
            "",
            f"**Generated at:** {self.run_start_time.isoformat()}",
            f"**Total examples:** {len(examples)}",
            "",
            "## Statistics",
            "",
            f"- Attempted: {self.stats['attempted']}",
            f"- Generated: {self.stats['generated']}",
            f"- Validation failures: {self.stats['validation_failures']}",
            f"- Instruction failures: {self.stats['instruction_failures']}",
            f"- Binding failures: {self.stats['binding_failures']}",
            "",
            "## Tables Used",
            ""
        ]

        # Count by table
        table_counts = {}
        for ex in examples:
            table_counts[ex.table] = table_counts.get(ex.table, 0) + 1
        for table, count in sorted(table_counts.items()):
            lines.append(f"- {table}: {count}")

        lines.extend(["", "## Composition Patterns Used", ""])

        # Count by pattern
        pattern_counts = {}
        for ex in examples:
            pattern_counts[ex.composition_pattern] = pattern_counts.get(ex.composition_pattern, 0) + 1
        for pattern, count in sorted(pattern_counts.items()):
            lines.append(f"- {pattern}: {count}")

        lines.extend(["", "## Instruction Styles", ""])

        # Count by style
        style_counts = {}
        for ex in examples:
            style_counts[ex.instruction_style] = style_counts.get(ex.instruction_style, 0) + 1
        for style, count in sorted(style_counts.items()):
            lines.append(f"- {style}: {count}")

        lines.extend(["", "## Sample Outputs", ""])

        # Show first 3 examples
        for i, ex in enumerate(examples[:3]):
            lines.extend([
                f"### Example {i+1}",
                "",
                f"**Instruction:** {ex.instruction}",
                "",
                "```kql",
                ex.query,
                "```",
                "",
                f"**Primitives:** {', '.join(ex.primitives_used)}",
                ""
            ])

        return "\n".join(lines)

    def _print_summary(self, target_count: int) -> None:
        """Print summary statistics."""
        print()
        print("=" * 50)
        print("Generation Summary")
        print("=" * 50)
        print(f"Target: {target_count}")
        print(f"Generated: {self.stats['generated']}")
        print(f"Attempts: {self.stats['attempted']}")
        print(f"Validation failures: {self.stats['validation_failures']}")
        print(f"Instruction failures: {self.stats['instruction_failures']}")
        print(f"Binding failures: {self.stats['binding_failures']}")

        if self.stats['generated'] > 0:
            success_rate = self.stats['generated'] / self.stats['attempted'] * 100
            print(f"Success rate: {success_rate:.1f}%")
