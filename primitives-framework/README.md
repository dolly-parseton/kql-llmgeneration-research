# primitives-framework

Experimental approach to generating KQL training data using composable primitives.

## The Idea

Instead of scraping queries from the wild (which turned out messy), define KQL as atomic building blocks:

- **Primitives**: Single operations like `where.temporal`, `summarize.count`, `extend.arithmetic`
- **Compositions**: Rules for how primitives combine into query patterns
- **Schemas**: Table definitions with semantic metadata (error codes, dimension columns, etc.)

Generate queries by selecting primitives, binding them to schemas, and composing according to rules. This gives control over language coverage and query complexity.

## Current State

| Category | Count |
|----------|-------|
| Primitives | 79 |
| Compositions | 20 |
| Semantic Schemas | 8 |

### Primitives (79 total)

**Tier 1 - Core (36 primitives)**
- `tier1-core-primitives.json` - where, extend, project, summarize operators
- `tier1-platform-primitives.json` - timestamp normalization, JSON parsing, Azure AD fields

**Tier 2 - Extended (43 primitives)**
- `tier2-string-primitives.json` - tostring, split, parse_json, strcat, extract, etc.
- `tier2-logic-primitives.json` - isnotempty, case, coalesce, isnull
- `tier2-where-string-operators.json` - has, contains, =~, in~, startswith
- `tier2-join-primitives.json` - inner, leftouter, leftanti, leftsemi
- `tier2-ordering-primitives.json` - sort, top, take, distinct
- `tier2-temporal-primitives.json` - now, bin, startofday
- `tier2-aggregation-primitives.json` - countif, make_list

### Compositions (20 patterns)

- `core-composition-rules.json` - filter→aggregate→order, multi-aggregation, temporal binning
- `join-composition-rules.json` - filter→join, distinct→join patterns
- `string-composition-rules.json` - parse_json→extend, split→array patterns
- `distinct-composition-rules.json` - deduplication patterns

### Semantic Schemas (8 tables)

SigninLogs, AuditLogs, AADNonInteractiveUserSignInLogs, AADRiskyUsers, DeviceEvents, DeviceInfo, DeviceNetworkInfo, IdentityInfo

Each schema includes:
- Primary timestamp column (with normalization flag for XDR tables)
- Dimension columns for grouping/filtering
- Semantic values (error codes, status mappings)
- Semantic concepts (reusable filter patterns like "failed_signin")

## Structure

```
├── primitives/          # 79 atomic KQL operations
├── compositions/        # 20 query patterns
├── schemas/
│   ├── semantic/        # 8 table schemas with domain knowledge
│   ├── *.schema.json    # JSON schemas for validation
│   └── csl/             # Raw CSL table definitions
├── templates/           # Templates for creating new definitions
├── examples/            # Example primitives and compositions
└── docs/                # Design documentation (deep dive)
```

## What Works

- Primitives and compositions are defined based on analyzing 14k real analytics rules
- Coverage estimates: Tier 1 (~40-50%), Tier 1+2 (~75-90%)
- Basic generator code exists in `kql-training-data/generator/`

## What Doesn't Work Yet

Early query generation attempts revealed issues:
- LLM-generated instructions from queries were inconsistent
- Going query → instruction creates incoherent training pairs
- The approach of working backwards (query first, then instruction) isn't producing useful training data

## Future Direction

Thinking about an intermediate structured format instead of direct query generation. Have the LLM produce a JSON structure describing the query intent (primitives to use, bindings, composition pattern), then programmatically convert that to KQL. This avoids the query→instruction coherence problem and might be more flexible.

See the main project README for more context on this idea.

## Related Files

- `analytics-rules-usage-analysis.md` - Analysis of 14k queries that drove primitive prioritization
- `docs/` - Detailed framework design documentation
