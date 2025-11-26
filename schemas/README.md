# Log Analytics Table Schemas

CSL schema definitions for 840 Azure Log Analytics tables. Generated from Microsoft Learn documentation.

## Format

Each `.csl` file contains a `.create-merge table` statement with:
- Table name
- Column names and types
- Column descriptions as comments

Example:
```
.create-merge table SecurityEvent (
    // The Security context for services or users.
    Account: string,
    // The identifier that the provider used to identify the event.
    EventID: int,
    // The time stamp when the event was generated on the computer.
    TimeGenerated: datetime,
    ...
)
```

## Usage

These schemas are used by `kql-validator-cli` for semantic validation:

```bash
./KqlValidatorCli --stdin --with-semantics --schema-dir ./schemas/csl < query.kql
```

The validator checks that:
- Referenced tables exist
- Column names are valid for the table
- Column types match the operations

## Common Tables

Security/Sentinel:
- `securityevent.csl` - Windows Security Events
- `signinlogs.csl` - Azure AD Sign-in Logs
- `azureactivity.csl` - Azure Activity Log
- `commonsecuritylog.csl` - CEF format logs
- `syslog.csl` - Linux Syslog

Defender:
- `deviceprocessevents.csl` - Process execution
- `devicenetworkevents.csl` - Network connections
- `devicefileevents.csl` - File operations

## Source

Scraped from Microsoft Learn KQL documentation. See `manifest.json` (not included) for source URLs and generation timestamps.
