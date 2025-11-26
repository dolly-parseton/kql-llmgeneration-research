# Primitive Structure

## Naming Convention

Primitives follow a hierarchical naming pattern:

```
{operator}.{type_variant}.{semantic_variant}
```

### Components

**Operator**: The KQL tabular operator this primitive implements
- Examples: `where`, `extend`, `summarize`, `project`, `join`

**Type Variant**: The data type(s) this primitive operates on
- Examples: `temporal`, `numeric`, `string`, `categorical`, `dynamic`
- Use `any` for type-agnostic operations

**Semantic Variant**: The specific operation within the type
- Examples: `relative_past`, `threshold_above`, `contains`, `ratio`

### Examples

```
where.temporal.relative_past       # Filter by time relative to now
where.numeric.threshold_above      # Filter where number > threshold
where.string.contains              # Filter where string contains substring

extend.arithmetic.ratio            # Create ratio column
extend.temporal.duration           # Calculate time difference
extend.string.concatenate          # Combine strings

summarize.count                    # Count rows (no type variant needed)
summarize.avg                      # Average measure
summarize.percentile               # Calculate percentile

project.select.explicit            # Select specific columns
project.select.rename              # Select and rename columns

join.inner                         # Inner join (type applies to key column)
join.leftouter                     # Left outer join
```

## Primitive Definition Schema

### Required Fields

```json
{
  "primitive_id": "string",           // Unique identifier: operator.type.semantic
  "operator": "string",               // KQL operator name
  "description": "string",            // What this primitive does
  "input_requirements": {             // What columns/values are needed
    "required_columns": [
      {
        "slot": "string",             // Name of the slot
        "types": ["string"],          // Allowed column types
        "cardinality": "single|multiple"  // Optional, default: single
      }
    ],
    "optional_columns": [...],        // Same structure
    "required_values": [              // Non-column values needed
      {
        "slot": "string",
        "type": "string",             // Value type
        "examples": ["string"]        // Example values
      }
    ],
    "required_tables": [...]          // For operators like join, union
  },
  "kql_template": "string",           // Template with {slot} placeholders
  "scalar_functions": ["string"],     // Scalar functions used
  "aggregation_functions": ["string"], // Aggregation functions used (if any)
  "examples": [                       // Concrete examples
    {
      "description": "string",
      "bound_to_schema": {            // Schema binding
        "table": "string",
        "columns": {
          "slot_name": "column_name"
        }
      },
      "slot_bindings": {              // Actual values
        "slot_name": "value"
      },
      "kql": "string"                 // Generated KQL
    }
  ]
}
```

### Optional Fields

```json
{
  "tags": ["string"],                 // Categorization tags
  "complexity": "simple|moderate|complex",
  "semantic_equivalents": ["string"], // Other primitive IDs with same semantics
  "notes": "string",                  // Additional information
  "related_primitives": ["string"]    // Other relevant primitives
}
```

## Slot Types

### Column Slots

Reference columns in the schema:

```json
{
  "slot": "measure_col",
  "types": ["int", "long", "real"],
  "cardinality": "single"
}
```

- **slot**: Name used in kql_template as `{measure_col}`
- **types**: KQL data types this column can be
- **cardinality**: `single` (one column) or `multiple` (array of columns)

### Value Slots

Literal values or parameters:

```json
{
  "slot": "threshold",
  "type": "numeric",
  "examples": [100, 1000, 50]
}
```

- **slot**: Name used in kql_template as `{threshold}`
- **type**: Expected value type (numeric, string, timespan, identifier, boolean)
- **examples**: Sample values for this slot

### Table Slots

For operators that reference multiple tables:

```json
{
  "slot": "right_table",
  "type": "table"
}
```

## Type System

### KQL Data Types

Match KQL's scalar data types:
- `string` - Text data
- `int` - 32-bit integer
- `long` - 64-bit integer
- `real` - Floating point
- `decimal` - High-precision decimal
- `datetime` - Timestamp
- `timespan` - Duration
- `bool` - Boolean
- `guid` - Globally unique identifier
- `dynamic` - JSON-like structured data

### Type Groupings

For convenience, use logical groupings:

- **numeric**: `int`, `long`, `real`, `decimal`
- **temporal**: `datetime`, `timespan`
- **categorical**: `string`, `int`, `long`, `bool`
- **any**: Any type (for type-agnostic operations)

### Type Compatibility

When slots reference multiple columns, they must be type-compatible:

```json
// Valid: Both numeric
{
  "slot": "numerator_col",
  "types": ["int", "long", "real"]
},
{
  "slot": "denominator_col",
  "types": ["int", "long", "real"]
}

// Invalid: Incompatible types for arithmetic
{
  "slot": "col1",
  "types": ["string"]
},
{
  "slot": "col2",
  "types": ["int"]
}
```

## Template Syntax

KQL templates use `{slot_name}` placeholders:

### Simple Substitution

```json
"kql_template": "| where {col} > {threshold}"
```

Bindings:
```json
{
  "col": "ResponseTime",
  "threshold": 1000
}
```

Result:
```kql
| where ResponseTime > 1000
```

### Array Slots

For multiple columns:

```json
"kql_template": "| project {col_list}"
```

Bindings:
```json
{
  "col_list": ["TimeGenerated", "User", "Action"]
}
```

Result:
```kql
| project TimeGenerated, User, Action
```

### Object Slots

For rename mappings:

```json
"kql_template": "| project {rename_mappings}"
```

Bindings:
```json
{
  "rename_mappings": {
    "Timestamp": "TimeGenerated",
    "User": "AccountName"
  }
}
```

Result:
```kql
| project Timestamp=TimeGenerated, User=AccountName
```

### Conditional Slots

For optional components:

```json
"kql_template": "| summarize {aggregations} by {grouping}{time_bin}"
```

If `time_bin` is present, include it; otherwise omit.

## Complete Example

### Definition

```json
{
  "primitive_id": "where.numeric.threshold_above",
  "operator": "where",
  "description": "Filter rows where numeric column exceeds threshold",
  "input_requirements": {
    "required_columns": [
      {
        "slot": "measure_col",
        "types": ["int", "long", "real"]
      }
    ],
    "required_values": [
      {
        "slot": "threshold",
        "type": "numeric",
        "examples": [10, 100, 1000]
      }
    ]
  },
  "kql_template": "| where {measure_col} > {threshold}",
  "scalar_functions": [],
  "examples": [
    {
      "description": "Filter high-duration requests",
      "bound_to_schema": {
        "table": "RequestLogs",
        "columns": {
          "measure_col": "DurationMs"
        }
      },
      "slot_bindings": {
        "measure_col": "DurationMs",
        "threshold": 5000
      },
      "kql": "RequestLogs\n| where DurationMs > 5000"
    }
  ],
  "tags": ["filter", "numeric", "comparison"],
  "complexity": "simple"
}
```

### Usage in Generation

1. **Select primitive**: `where.numeric.threshold_above`
2. **Bind to schema**: Find numeric columns in target table
3. **Generate value**: Choose threshold appropriate to column semantics
4. **Substitute template**: Replace `{measure_col}` and `{threshold}`
5. **Output**: `| where DurationMs > 5000`

## Special Cases

### Aggregation Primitives

Aggregation functions are simpler - they're building blocks:

```json
{
  "primitive_id": "summarize.count",
  "operator": "summarize",
  "description": "Count rows",
  "input_requirements": {},
  "kql_fragment": "count()",
  "result_col_pattern": "Count",
  "requires_measure": false
}
```

Note: Uses `kql_fragment` instead of `kql_template` because summarize primitives combine via composition rules.

### Join Primitives

Joins reference multiple tables:

```json
{
  "primitive_id": "join.inner.single_key",
  "operator": "join",
  "description": "Inner join on single key column",
  "input_requirements": {
    "required_tables": [
      {"slot": "left_table", "type": "table"},
      {"slot": "right_table", "type": "table"}
    ],
    "required_columns": [
      {"slot": "key_col", "types": ["string", "int", "long", "guid"]}
    ]
  },
  "kql_template": "{left_table}\n| join kind=inner ({right_table}) on {key_col}",
  "scalar_functions": []
}
```

### Plugin Primitives

Plugins have their own syntax:

```json
{
  "primitive_id": "plugin.autocluster",
  "operator": "evaluate",
  "description": "Automatically find common patterns in categorical data",
  "input_requirements": {
    "required_values": [
      {"slot": "size_weight", "type": "numeric"},
      {"slot": "num_seeds", "type": "numeric"}
    ]
  },
  "kql_template": "| evaluate autocluster(SizeWeight={size_weight}, NumSeeds={num_seeds})",
  "scalar_functions": []
}
```

## Validation Rules

When defining primitives:

1. **Unique IDs**: No two primitives share the same `primitive_id`
2. **Type Safety**: Slot types must be valid KQL types
3. **Template Validity**: All slots in template must be defined in requirements
4. **Example Completeness**: At least one example with full schema binding
5. **Semantic Clarity**: Description clearly explains what primitive does

## Best Practices

### Do ✅

- Use descriptive semantic variant names: `threshold_above` not `gt`
- Include multiple examples showing different use cases
- Tag primitives for easy searching
- Link related primitives
- Document scalar functions used

### Don't ❌

- Create primitives for tiny variations (use composition instead)
- Use ambiguous slot names: `col1`, `col2` (prefer: `start_time`, `end_time`)
- Omit type constraints (enforce type safety)
- Forget examples (they're critical for validation)
- Mix multiple concerns in one primitive (keep atomic)

## Summary

Primitive definitions are:
- **Structured**: Clear schema with required/optional fields
- **Type-Safe**: Column types and value types enforced
- **Schema-Bindable**: Abstract until bound to real tables/columns
- **Composable**: Designed to combine via composition rules
- **Validated**: Examples ensure correctness

This structure enables systematic generation of comprehensive KQL training data.
