# Framework Philosophy

## Design Goals

### 1. Comprehensive Language Coverage

Generate training data that exercises all meaningful KQL constructs:
- All tabular operators
- Common scalar functions
- Aggregation functions
- Type-specific operations (string, numeric, temporal, dynamic)
- Complex patterns (joins, aggregations, subqueries)

### 2. Systematic Composability

Primitives should combine predictably:
- Clear composition rules
- Type compatibility enforced
- Schema-aware binding
- Measurable complexity progression

### 3. Training Data Diversity

Generate varied implementations of semantically equivalent queries:
- Multiple implementation patterns (let vs. direct, formatting variations)
- Semantic equivalence classes (has vs. contains)
- Variable naming conventions
- Different complexity levels for same intent

### 4. Real-World Alignment

Prioritize patterns that appear in actual KQL usage:
- Usage-driven primitive priority (common patterns first)
- Realistic schema binding
- Practical query patterns from analytics rules
- Avoid over-representation of obscure functions

## Core Principles

### Operator-Centric Organization

KQL queries flow through **tabular operators** that transform data:

```
Table → Operator → Operator → Operator → Results
```

Primitives map directly to these operators:
- `where` → Filtering primitives
- `extend` → Column derivation primitives
- `summarize` → Aggregation primitives
- `project` → Column selection primitives
- `join` → Table combination primitives
- etc.

This ensures primitives align with how KQL queries are actually constructed.

### Type-Aware Variants

Different data types enable different operations:

```
Temporal:  where TimeGenerated >= ago(1h)
Numeric:   where Count > 100
String:    where EventType == "Failed Login"
Dynamic:   where Properties.severity == "high"
```

Each operator primitive has **type variants** for applicable data types.

### Semantic Variants

Even within a type, different logical operations exist:

```
Numeric Comparisons:
  - threshold_above:  > threshold
  - threshold_below:  < threshold
  - range:            between (low .. high)
  - equals:           == value

String Patterns:
  - contains:         contains substring
  - startswith:       startswith prefix
  - matches_regex:    matches regex pattern
  - equals:           == exact_value
```

These are **semantic variants** within a type.

### Schema Binding

Primitives are abstract until bound to a schema:

```json
{
  "primitive": "where.temporal.relative_past",
  "slots": {
    "time_col": "datetime",
    "duration": "timespan"
  }
}
```

Binding to schema:
```json
{
  "table": "SecurityEvent",
  "bindings": {
    "time_col": "TimeGenerated",
    "duration": "24h"
  }
}
```

Produces:
```kql
SecurityEvent
| where TimeGenerated >= ago(24h)
```

### Composition Over Monoliths

Rather than defining "count by dimension with time binning and multiple aggregations" as a single primitive, we:

1. Define atomic primitives: `summarize.count`, `summarize.avg`, `summarize.sum`
2. Define composition rule: `summarize.multi_aggregate`
3. Apply rule to combine primitives

This creates exponentially more training variety from a smaller primitive set.

## Complexity Tiers

### Tier 1: Core Operators (Must Cover)

Essential for any KQL query generation:
- `where` (all type variants)
- `extend` (arithmetic, string, temporal)
- `summarize` (count, sum, avg, min, max, dcount)
- `project` (select, rename, reorder, exclude)
- `join` (inner, leftouter, leftanti, leftsemi)
- `union`
- `sort` / `top` / `take`
- `distinct`

### Tier 2: Common Functions (Should Cover)

Frequently used in real queries:
- String manipulation (strcat, split, substring, extract)
- Temporal functions (bin, datetime_part, ago, now)
- Conditional logic (iff, case, coalesce)
- Type conversions (tostring, toint, todatetime)
- Dynamic data (parse_json, bag_pack, mv-expand)
- Common aggregations (percentile, make_set, make_list, arg_max, arg_min)

### Tier 3: Specialized Functions (Nice to Have)

Domain-specific or advanced:
- Geo functions (geo_distance, geo_point_in_polygon)
- Graph operators (graph-match, graph-shortest-paths)
- Series analysis (series_decompose, series_outliers)
- ML plugins (evaluate autocluster, evaluate basket)
- Advanced statistical functions (tdigest, hll)

Priority: Cover Tier 1 completely, Tier 2 based on usage frequency, Tier 3 only if analytics rules show significant usage.

## Training Data Generation Strategy

### Stage 1: Atomic Queries

Generate single-primitive queries to teach basic operations:
```kql
SecurityEvent | where TimeGenerated >= ago(1h)
SecurityEvent | extend Duration = EndTime - StartTime
SecurityEvent | summarize count() by Computer
```

### Stage 2: Simple Composition

Chain 2-3 primitives with common patterns:
```kql
SecurityEvent
| where TimeGenerated >= ago(24h)
| summarize EventCount = count() by Computer
| sort by EventCount desc
```

### Stage 3: Complex Composition

Multi-aggregations, joins with filtering:
```kql
let high_risk = ThreatIntel
    | where ConfidenceScore > 80;
SecurityEvent
| where TimeGenerated >= ago(7d)
| join kind=inner (high_risk) on IPAddress
| summarize Events = count(), UniqueUsers = dcount(UserName) by IPAddress, ThreatType
| sort by Events desc
```

### Stage 4: Advanced Patterns

Sequential joins, complex aggregations, plugins:
```kql
let user_stats = SecurityEvent
    | where TimeGenerated >= ago(30d)
    | summarize LoginCount = count() by UserName;
SigninLogs
| where TimeGenerated >= ago(1h)
| where ResultType != "0"
| join kind=inner (user_stats) on $left.UserPrincipalName == $right.UserName
| join kind=leftouter (ThreatIntel) on IPAddress
| summarize FailedLogins = count(), ThreatScore = max(ConfidenceScore) by UserPrincipalName
| where FailedLogins > 5
```

## Coverage Metrics

Track what the primitive catalog covers:

### Operator Coverage
- % of documented tabular operators with primitives
- % of real-world queries reconstructable

### Function Coverage
- % of scalar functions used in primitives
- % of aggregation functions with primitives
- Weighted by usage frequency

### Type Coverage
- % of data types with type-specific variants
- Cross-product coverage (operator × type)

### Pattern Coverage
- % of common query patterns from analytics rules
- Composition depth distribution

### Semantic Coverage
- % of documented semantic variants (case-sensitive, negations, etc.)
- Equivalence class coverage

## Validation Strategy

### Syntactic Validation
Every generated query must:
- Parse correctly (KqlValidator)
- Bind to valid schema elements
- Follow KQL syntax rules

### Semantic Validation
Generated queries should:
- Make logical sense (not comparing strings to numbers)
- Use appropriate aggregations for column types
- Respect cardinality (group-by on high-cardinality OK, aggregating low-cardinality odd)

### Realism Validation
Sample generated queries and check:
- Do they resemble real KQL queries?
- Are they solving plausible problems?
- Would a human write something similar?

### Coverage Validation
After generation:
- Measure operator/function/type coverage
- Identify gaps (what's missing?)
- Prioritize primitives to fill gaps

## Evolution Strategy

The framework should evolve based on:

1. **Analytics Rule Analysis**: What appears in real queries?
2. **Usage Data**: What operators/functions are most common?
3. **Coverage Gaps**: What's underrepresented in training data?
4. **LLM Performance**: What query types does the model struggle with?

This ensures the framework stays grounded in practical needs rather than theoretical completeness.

## Anti-Patterns to Avoid

### ❌ Over-Specification
Don't create separate primitives for minor variations:
```
Bad:  summarize.count_by_1_dimension
      summarize.count_by_2_dimensions
      summarize.count_by_3_dimensions

Good: summarize.count
      + composition rule that handles N dimensions
```

### ❌ Premature Optimization
Don't worry about generation performance yet:
```
Bad:  Trying to minimize primitive count
Good: Clear, composable primitives even if numerous
```

### ❌ Documentation Completeness Trap
Don't create primitives just because a function exists:
```
Bad:  Primitive for every geo function (30+)
Good: Primitives for commonly-used geo patterns
```

### ❌ Ignoring Real Usage
Don't build based solely on documentation:
```
Bad:  Equal weight to all operators
Good: Prioritize based on analytics rule frequency
```

## Summary

This framework balances:
- **Systematic coverage** of the KQL language
- **Practical focus** on real-world query patterns
- **Composability** for training data diversity
- **Measurability** to track progress and gaps

The goal: Generate training data that teaches an LLM the full spectrum of KQL while prioritizing patterns that matter most in practice.
