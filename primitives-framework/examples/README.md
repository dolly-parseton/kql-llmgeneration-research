# Examples

Sample primitive and composition definitions.

## Files

- `primitive-examples.json` - Tier 1 core primitives (where, extend, project, summarize)
- `tier2-primitive-examples.json` - Tier 2 specialized primitives (string, joins, ordering)
- `composition-examples.json` - Query patterns showing how primitives combine

## Format

Each primitive example shows:
- The primitive definition with its KQL template
- Input requirements (column types, value types)
- Concrete examples with schema bindings

Each composition example shows:
- The pattern definition
- Which primitives it uses
- A complete query with breakdown of how it decomposes into primitives
