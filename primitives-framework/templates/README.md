# Templates

Templates for creating new framework definitions. Copy and modify these when adding new primitives or compositions.

## Files

- `primitive-template.json` - Basic primitive (where, extend, etc.)
- `tier2-primitive-template.json` - Advanced primitive (joins, string functions)
- `composition-template.json` - Query pattern combining multiple primitives
- `semantic-schema-template.json` - Table schema with domain metadata

## Usage

1. Copy the appropriate template
2. Remove the `$comment` field
3. Fill in the required fields
4. Validate with `python3 -m json.tool <file>`
5. Move to the appropriate directory (`primitives/`, `compositions/`, etc.)
