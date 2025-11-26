# Composition Rules

Composition rules define how atomic primitives combine to form more complex query patterns.

## Purpose

While primitives are atomic operations, real KQL queries chain multiple operations together:

```kql
SecurityEvent
| where TimeGenerated >= ago(24h)        // Primitive 1: filter
| extend Duration = EndTime - StartTime  // Primitive 2: derive
| summarize count() by Computer          // Primitive 3: aggregate
| sort by count_ desc                    // Primitive 4: order
```

Composition rules encode:
1. **Which primitives can chain together** (type compatibility)
2. **Common patterns** that appear in real queries
3. **Constraints** on how primitives combine
4. **Implementation variants** for the same logical operation

## Types of Composition

### 1. Sequential Composition

The simplest form: `primitive1 → primitive2`

**Example:** Filter then aggregate
```kql
SecurityEvent
| where TimeGenerated >= ago(1h)     // where.temporal.relative_past
| summarize count() by Computer      // summarize.count
```

**Rule:**
- Any `where` primitive can precede any other operator
- Any `extend` primitive can precede most operators
- `summarize` typically comes before `sort`/`top`/`take`

### 2. Multi-Operation Composition

Multiple primitives of the same type in sequence.

**Example:** Multiple where clauses (AND logic)
```kql
SecurityEvent
| where TimeGenerated >= ago(24h)    // where.temporal.relative_past
| where EventID in (4624, 4625)      // where.categorical.in_list
| where Computer startswith "DC"     // where.string.startswith
```

**Rule:** Multiple `where` clauses compose with AND semantics.

### 3. Multi-Aggregation Composition

Combining multiple aggregation functions with shared grouping.

**Example:** Multiple metrics per group
```kql
SecurityEvent
| summarize
    EventCount = count(),              // summarize.count
    UniqueAccounts = dcount(Account),  // summarize.dcount
    LatestEvent = max(TimeGenerated)   // summarize.max
  by Computer
```

**Rule:** Multiple aggregation primitives → single `summarize` statement with shared `by` clause.

### 4. Join Composition

Combining tables with optional filtering/aggregation on either side.

**Example:** Filter then join
```kql
SecurityEvent
| where TimeGenerated >= ago(7d)     // where primitive on left
| join kind=inner (
    IdentityInfo                      // join.inner primitive
  ) on Account
```

**Rule:** Joins can have pre-filters on left table, and subqueries (filters, aggregations) on right table.

### 5. Temporal Binning with Aggregation

Time-series aggregation pattern.

**Example:** Aggregate by time buckets
```kql
SecurityEvent
| summarize count() by bin(TimeGenerated, 1h)
```

**Rule:** `bin()` function in the `by` clause creates time-series aggregations.

## Composition Rule Structure

### Basic Pattern

```json
{
  "composition_id": "pattern_name",
  "description": "What this composition achieves",
  "primitives_used": [
    {"primitive_id": "...", "order": 1},
    {"primitive_id": "...", "order": 2}
  ],
  "constraints": {
    "type_compatibility": "...",
    "ordering_rules": "...",
    "shared_bindings": "..."
  },
  "template": "KQL pattern template",
  "examples": [...]
}
```

## Common Composition Patterns

### Pattern 1: Filter → Aggregate → Order

**Description:** Filter data, aggregate metrics, sort by results

**Primitives:**
1. `where.*` (one or more)
2. `summarize.*` (one or more aggregations)
3. `sort` or `top`

**Example:**
```kql
SigninLogs
| where TimeGenerated >= ago(1h)
| where ResultType != 0
| summarize FailedAttempts = count() by UserPrincipalName
| sort by FailedAttempts desc
```

**Usage:** ~30% of analytics rules follow this pattern

---

### Pattern 2: Filter → Extend → Filter

**Description:** Filter, derive new column, filter on derived column

**Primitives:**
1. `where.*` (initial filter)
2. `extend.*` (derive column)
3. `where.*` (filter on derived column)

**Example:**
```kql
UserSessions
| where StartTime >= ago(24h)
| extend Duration = EndTime - StartTime
| where Duration > 1h
```

**Usage:** Common for derived metric filtering

---

### Pattern 3: Multiple Aggregations with Shared Grouping

**Description:** Calculate multiple metrics per group in single statement

**Primitives:**
- Multiple `summarize.*` aggregations
- Shared grouping columns

**Example:**
```kql
SecurityEvent
| summarize
    TotalEvents = count(),
    UniqueAccounts = dcount(Account),
    LatestEvent = max(TimeGenerated)
  by Computer, EventID
```

**Usage:** ~15% of analytics rules use multi-aggregation

---

### Pattern 4: Temporal Aggregation

**Description:** Aggregate metrics into time buckets

**Primitives:**
- One or more `summarize.*` aggregations
- `bin()` function on datetime column

**Special rule:** `bin()` creates time-series dimension

**Example:**
```kql
ApiLogs
| where Timestamp >= ago(7d)
| summarize
    Requests = count(),
    AvgDuration = avg(Duration)
  by bin(Timestamp, 1h), Endpoint
```

**Usage:** ~10% of analytics rules use time binning

---

### Pattern 5: Join with Pre-Aggregation

**Description:** Aggregate right table before joining

**Primitives:**
1. `where.*` on left table (optional)
2. `summarize.*` on right table
3. `join.*` primitive

**Example:**
```kql
SigninLogs
| where TimeGenerated >= ago(1h)
| join kind=inner (
    SecurityEvent
    | where TimeGenerated >= ago(24h)
    | summarize EventCount = count() by Account
  ) on $left.UserPrincipalName == $right.Account
```

**Usage:** Common for enriching with aggregated metrics

---

### Pattern 6: Filter → Project → Aggregate

**Description:** Filter, select columns, then aggregate

**Primitives:**
1. `where.*`
2. `project.*`
3. `summarize.*`

**Example:**
```kql
SecurityEvent
| where TimeGenerated >= ago(1h)
| project Computer, Account, EventID
| summarize EventCount = count() by Computer
```

**Note:** Often `project` is redundant before `summarize`, but appears in real queries

---

### Pattern 7: Union → Filter → Aggregate

**Description:** Combine multiple tables, then filter and aggregate

**Primitives:**
1. `union` (multiple tables)
2. `where.*`
3. `summarize.*`

**Example:**
```kql
union SecurityEvent, Syslog
| where TimeGenerated >= ago(1h)
| summarize count() by Type
```

**Usage:** ~2% of analytics rules use union

## Composition Constraints

### Type Compatibility

**Column Type Propagation:**
- `where` filters preserve all columns and types
- `extend` adds columns without removing existing ones
- `summarize` replaces all columns with aggregation results and group keys
- `project` replaces all columns with selected ones

**Example incompatibility:**
```kql
Table
| project Column1, Column2      // Only Column1, Column2 exist now
| summarize count() by Column3  // ERROR: Column3 doesn't exist
```

### Ordering Constraints

**Valid orderings:**
- `where` → any operator ✅
- `extend` → any operator ✅
- `summarize` → `where` (filter aggregated results) ✅
- `summarize` → `sort`/`top`/`take` ✅
- `summarize` → `summarize` ❌ (can't aggregate aggregations directly)
- `project` → `extend` using non-projected columns ❌

### Shared Bindings

When primitives share column references, they must be compatible:

**Example:**
```kql
Table
| where TimeGenerated >= ago(1h)  // TimeGenerated: datetime
| extend Hour = datetime_part("hour", TimeGenerated)  // Reuses TimeGenerated
```

The `extend` primitive must reference a column that exists after `where`.

## Implementation Variants

The same logical composition can have multiple implementations:

### Variant 1: Direct Subquery
```kql
SecurityEvent
| join kind=inner (
    IdentityInfo
    | where IsActive == true
  ) on Account
```

### Variant 2: Let Statement
```kql
let active_users = IdentityInfo
    | where IsActive == true;
SecurityEvent
| join kind=inner (active_users) on Account
```

### Variant 3: Materialize
```kql
let active_users = materialize(
    IdentityInfo
    | where IsActive == true
);
SecurityEvent
| join kind=inner (active_users) on Account
```

**All three are semantically equivalent** but vary in readability and performance characteristics.

## Complexity Levels

Compositions increase complexity:

**Level 1: Simple (2-3 primitives)**
```kql
Table | where ... | summarize ...
```

**Level 2: Moderate (4-6 primitives)**
```kql
Table | where ... | extend ... | where ... | summarize ... | sort ...
```

**Level 3: Complex (7+ primitives or joins)**
```kql
Table1 | where ... | join (Table2 | where ... | summarize ...) | extend ... | summarize ...
```

**Level 4: Very Complex (multiple joins, nested subqueries)**
```kql
let T1 = Table1 | where ... | summarize ...;
let T2 = Table2 | where ... | summarize ...;
T1 | join (T2) ... | join (Table3) ... | summarize ...
```

## Generation Strategy

When generating queries:

1. **Select composition pattern** based on desired complexity
2. **Choose primitives** that fit the pattern
3. **Bind to schema** ensuring type compatibility
4. **Apply constraints** (ordering, type propagation)
5. **Select implementation variant** (direct, let, materialize)
6. **Generate KQL** from composed template

## Validation

Composed queries must:
1. ✅ **Respect ordering constraints**
2. ✅ **Maintain type compatibility**
3. ✅ **Use valid column references** (no references to columns that don't exist)
4. ✅ **Follow KQL syntax rules**
5. ✅ **Make logical sense** (semantically meaningful)

## Next Steps

With composition rules defined:
1. Generate queries at varying complexity levels
2. Test against real schemas
3. Validate with KqlValidator
4. Measure coverage of real analytics rules
5. Identify missing patterns and primitives

---

This composition framework enables systematic generation of realistic KQL queries from atomic primitives.
