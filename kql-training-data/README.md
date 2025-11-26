# kql-training-data

Python CLI for extracting and processing KQL queries and other materials.

## Install

```bash
pip install -e .
```

## Commands

### Extract queries from files

Finds KQL queries in YAML, JSON, Markdown, and .kql files:

```bash
python -m kql_training_data.cli identify \
    --sources ./sources \
    --output ./identified-queries
```

### Validate queries

Validates extracted queries using the .NET validator:

```bash
python -m kql_training_data.cli validate \
    --input ./identified-queries \
    --output ./validated-queries \
    --schema-dir ./schemas/csl
```

### Generate training data

Generates query/instruction pairs using LLM (requires local LMStudio or compatible API):

```bash
python -m kql_training_data.cli generate-query \
    --count 100 \
    --output ./training-output \
    --llm-url http://localhost:1234
```

### Process documentation

Extracts structured info from KQL docs:

```bash
python -m kql_training_data.cli process-docs \
    --input ./raw-docs \
    --output ./processed-docs
```

## Supported File Types

- `.kql`, `.csl` - KQL query files
- `.yaml` - Analytics rules (Azure Sentinel format)
- `.json` - ARM templates
- `.md` - Markdown with KQL code blocks

## Output Format

Extracted queries are saved as YAML:

```yaml
source: /path/to/file.yaml
type: ANALYTICS_RULE
query: |-
  SecurityEvent
  | where EventID == 4625
  | summarize count() by Account
metadata:
  field_path: .query
```
