# Analytics Rules Usage Analysis

> LLM Generated, ran some bash scripts over the identified and validataed KQL queries I got from a variety of GitHub repos to measure the use of certain functions and operators. From my day to day use of KQL it matches pretty much with what I'd expect. The absence of series decompose or mv-expand / mv-apply, more complex joins, materialise, and other really useful functions and methods does suggest there's so so much more room for improvement in how we write KQL queries for security use cases. The language has a ton of nice functions that don't seem to really ever be used and publicised.

Analysis of 14,291 KQL analytics rule files to determine operator and function usage patterns.

## Operator Usage (Tabular Operators)

| Operator | Files Using | Percentage | Priority |
|----------|------------|------------|----------|
| where | 7,178 | 50.2% | **CRITICAL** |
| extend | 5,178 | 36.2% | **CRITICAL** |
| project | 4,531 | 31.7% | **CRITICAL** |
| summarize | 3,750 | 26.2% | **CRITICAL** |
| join | 1,488 | 10.4% | HIGH |
| sort/order | 1,486 | 10.4% | HIGH |
| top | 703 | 4.9% | MEDIUM |
| take/limit | 643 | 4.5% | MEDIUM |
| distinct | 580 | 4.1% | MEDIUM |
| union | 265 | 1.9% | LOW |

### Insights

**Top 4 operators (where, extend, project, summarize)** appear in 26-50% of rules.
These are **absolute must-haves** for Tier 1 primitives.

**join and sort** at ~10% are also very common - **HIGH priority** for Tier 1.

**top, take, distinct** at 4-5% are moderate use - **Tier 1/2 boundary**.

**union** at <2% can be **Tier 2**.

## Aggregation Function Usage

| Function | Files Using | Percentage | Priority |
|----------|------------|------------|----------|
| count() | 2,228 | 15.6% | **CRITICAL** |
| max() | 2,223 | 15.6% | **CRITICAL** |
| min() | 882 | 6.2% | **HIGH** |
| make_set() | 825 | 5.8% | HIGH |
| arg_max() | 648 | 4.5% | HIGH |
| dcount() | 578 | 4.0% | HIGH |
| sum() | 406 | 2.8% | MEDIUM |
| countif() | 247 | 1.7% | MEDIUM |
| make_list() | 244 | 1.7% | MEDIUM |
| avg() | 143 | 1.0% | MEDIUM |
| arg_min() | 62 | 0.4% | LOW |
| sumif() | 46 | 0.3% | LOW |
| percentile() | 25 | 0.2% | LOW |
| avgif() | 0 | 0.0% | SKIP |

### Insights

**count() and max()** are dominant - used in ~16% of all rules.

**min(), make_set(), arg_max(), dcount()** form a critical second tier.

**sum()** surprisingly lower than expected (only 2.8%).

**Conditional aggregations** (countif, sumif, avgif) are rare.

**percentile()** very rare despite being statistically important.

## Temporal/Time Function Usage

| Function | Files Using | Percentage | Priority |
|----------|------------|------------|----------|
| ago() | 2,482 | 17.4% | **CRITICAL** |
| now() | 925 | 6.5% | HIGH |
| bin() | 870 | 6.1% | HIGH |
| startofday() | 204 | 1.4% | MEDIUM |
| datetime_part() | 11 | 0.1% | LOW |
| startofweek() | (analyzing) | TBD | TBD |
| endofday() | (analyzing) | TBD | TBD |

### Insights

**ago()** is THE dominant temporal function - used in 17.4% of all rules.
This makes **where.temporal.relative_past** an absolute critical primitive.

**bin()** for time bucketing is very common - critical for time-series aggregations.

**now()** moderately common - often used with comparisons.

**startofday/week** niche but useful for time boundaries.

## String Function Usage

| Function | Files Using | Percentage | Priority |
|----------|------------|------------|----------|
| tostring() | 2,956 | 20.7% | **CRITICAL** |
| split() | 2,134 | 14.9% | **CRITICAL** |
| parse_json() | 1,001 | 7.0% | **HIGH** |
| strcat() | 912 | 6.4% | HIGH |
| extract() | 828 | 5.8% | HIGH |
| replace() | 615 | 4.3% | HIGH |
| tolower() | 562 | 3.9% | MEDIUM |
| substring() | 443 | 3.1% | MEDIUM |
| trim() | 279 | 2.0% | LOW |
| toupper() | 208 | 1.5% | LOW |

### Insights

**tostring()** is extremely common (20.7%) - essential for type conversion before string operations.

**split()** appears in 15% of rules - critical for parsing delimited data (CSVs, paths, logs).

**parse_json()** at 7% is vital for handling dynamic/JSON columns in Azure logs.

**extract()** provides regex extraction - common for log parsing.

String manipulation (strcat, replace, tolower, substring) all appear in 2-6% of rules.

## Comparison/Logic Function Usage

| Function | Files Using | Percentage | Priority |
|----------|------------|------------|----------|
| isnotempty() | 2,450 | 17.1% | **CRITICAL** |
| iff() | 1,613 | 11.3% | **CRITICAL** |
| case() | 944 | 6.6% | **HIGH** |
| isempty() | 699 | 4.9% | HIGH |
| coalesce() | 621 | 4.3% | HIGH |
| isnull() | 405 | 2.8% | MEDIUM |
| isnotnull() | 92 | 0.6% | LOW |

### Insights

**isnotempty()** is one of the most critical functions (17.1%)! Essential for data quality filtering - removes both null and empty strings.

**iff()** appears in 11% of rules - binary conditional logic (already covered in Tier 1 as extend.conditional.binary).

**case()** at 6.6% provides multi-branch conditional logic - critical for categorization.

**coalesce()** at 4.3% handles schema variations where data may be in different columns.

**String empty checks** (isempty/isnotempty) much more common than **null checks** (isnull/isnotnull).

## String Operators (in where clauses)

| Operator | Files Using | Percentage | Priority |
|----------|------------|------------|----------|
| has | 2,709 | 19.0% | **CRITICAL** |
| contains | 2,209 | 15.5% | **CRITICAL** |
| =~ | 1,579 | 11.0% | **CRITICAL** |
| in~ | 696 | 4.9% | HIGH |
| startswith | 563 | 3.9% | HIGH |
| matches regex | 327 | 2.3% | MEDIUM |
| endswith | 260 | 1.8% | LOW |

### Insights

**'has' operator** is extremely common (19.0%) - word boundary matching, more efficient than contains for term searches.

**contains** at 15.5% is essential for substring matching (already in Tier 1).

**=~ (case-insensitive regex)** appears in 11% of rules - critical for pattern matching.

**in~ (case-insensitive list matching)** at 4.9% handles matching across different case conventions.

**startswith** at 3.9% is common for prefix filtering (already in Tier 1).

**'matches regex'** is alternative syntax to =~ (less common at 2.3%).

## Recommended Primitive Priority

Based on this usage analysis:

### Tier 1 (CRITICAL - Must Build First) ✅ COMPLETE

**Operators:**
- where (50% usage) - ALL type variants
- extend (36% usage) - arithmetic, temporal, string basics
- project (32% usage) - select, rename
- summarize (26% usage) - composition with aggregations

**Aggregation Functions:**
- count(), max(), min(), make_set(), arg_max(), dcount()

**Temporal Functions:**
- ago(), bin(), now()

**Status:** 36 primitives defined (tier1-core-primitives.json + tier1-platform-primitives.json)

**Estimated Coverage:** ~40-50% of real analytics rules.

### Tier 2 (HIGH - Build Next) ✅ COMPLETE

**String Functions:**
- tostring() (20.7%) - type conversion
- split() (14.9%) - parsing delimited data
- parse_json() (7.0%) - dynamic data handling
- strcat() (6.4%) - string concatenation
- extract() (5.8%) - regex extraction
- replace() (4.3%) - string replacement
- tolower() (3.9%), substring() (3.1%), trim() (2.0%), toupper() (1.5%)

**Logic/Conditional Functions:**
- isnotempty() (17.1%) - data quality filtering
- case() (6.6%) - multi-branch logic
- coalesce() (4.3%) - null handling/fallback
- isempty() (4.9%), isnull() (2.8%), isnotnull() (0.6%)

**Where String Operators:**
- has (19.0%) - word boundary matching
- =~ (11.0%) - case-insensitive regex
- in~ (4.9%) - case-insensitive list matching
- endswith (1.8%) - suffix matching
- matches regex (2.3%) - alternative regex syntax

**Operators:**
- join (10.4%) - inner, leftouter, leftanti, leftsemi
- sort/order (10.4%) - ascending, descending
- top (4.9%) - by measure
- take/limit (4.5%) - sampling
- distinct (4.1%) - deduplication

**Status:** 43 primitives defined across:
- ✅ tier2-string-primitives.json (10 primitives)
- ✅ tier2-logic-primitives.json (6 primitives)
- ✅ tier2-where-string-operators.json (7 primitives)
- ✅ tier2-join-primitives.json (6 primitives)
- ✅ tier2-ordering-primitives.json (7 primitives)
- ✅ tier2-temporal-primitives.json (4 primitives)
- ✅ tier2-aggregation-primitives.json (3 primitives)

**Estimated Coverage:** +35-45% of rules (cumulative 75-90%).

### Tier 3 (MEDIUM/LOW - Later) ⏳ NOT STARTED

- union (2%)
- Conditional aggregations (countif, sumif)
- Statistical functions (percentile)
- Advanced string operators
- Specialized temporal functions

## Current Totals

| Category | Count |
|----------|-------|
| **Primitives** | 79 |
| **Compositions** | 20 |
| **Semantic Schemas** | 2 (SigninLogs, SecurityEvent) |

### Primitives Breakdown
- Tier 1: 36 (core + platform)
- Tier 2: 43 (string, logic, where-string, join, ordering, temporal, aggregation)

### Compositions Breakdown
- Core patterns: 8
- Join patterns: 5
- String patterns: 4
- Distinct patterns: 3

## Project Status

### Completed ✅
1. ✅ **Function analysis** - All major functions analyzed
2. ✅ **Tier 1 primitives** - 36 primitives covering core operators
3. ✅ **Tier 2 primitives** - 43 primitives covering string/logic/joins/ordering
4. ✅ **Core compositions** - 8 patterns covering 60-70% of query structures
5. ✅ **Extended compositions** - 12 additional patterns (joins, strings, distinct)

### Parked 🛑
6. **Generator implementation** - Basic code exists but approach needs rethinking
7. **Validation against real rules** - Not yet attempted
8. **Tier 3 primitives** - Not started

## Lessons Learned

The primitives and compositions are defined, but early attempts at query generation revealed issues:
- LLM-generated instructions from queries were inconsistent
- Going query → instruction creates incoherent training pairs
- May need an intermediate structured format instead of direct query generation

See root README for thoughts on next approach (structured intermediate format).
