# kql-validator-cli

.NET CLI tool for validating KQL queries using Microsoft's official Kusto.Language library.

## Build

```bash
cd KqlValidatorCli
dotnet build -c Release
```

## Usage

```bash
# Syntax validation only
./bin/Release/net9.0/KqlValidatorCli "SecurityEvent | where EventID == 4625"

# With semantic validation (validates column names against schema)
./bin/Release/net9.0/KqlValidatorCli --stdin --with-semantics --schema-dir ./schemas < query.kql
```

## Options

- `--stdin` - Read query from stdin
- `--with-semantics` - Enable semantic validation (requires schema)
- `--schema <file>` - Single .csl schema file
- `--schema-dir <dir>` - Directory of .csl schema files

## Output

Returns JSON with validation results:

```json
{
  "isValid": true,
  "query": "SecurityEvent | where EventID == 4625",
  "diagnostics": [],
  "metadata": {
    "hasSyntaxErrors": false,
    "hasSemanticErrors": false,
    "tables": ["SecurityEvent"],
    "columns": [{"table": "SecurityEvent", "name": "EventID"}],
    "functions": ["where"]
  }
}
```

## Schema Format

Expects .csl files with `.create-merge table` statements:

```
.create-merge table SecurityEvent (
    TimeGenerated: datetime,
    EventID: int,
    Account: string,
    Computer: string
)
```

## Requirements

- .NET 9.0 SDK
- Microsoft.Azure.Kusto.Language NuGet package (included)
