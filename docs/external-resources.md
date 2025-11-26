# External Resources

This document lists external repositories containing KQL queries that can be used as training data sources.

## Adding Query Sources

To add an external query source as a submodule:

```bash
# Create the sources directory structure
mkdir -p sources/analytics_rules
mkdir -p sources/kql_queries

# Add a submodule
git submodule add <repo-url> sources/<category>/<name>

# Example:
git submodule add https://github.com/Azure/Azure-Sentinel.git sources/analytics_rules/Azure-Sentinel
```

After adding submodules, run the identification command to extract queries:

```bash
python -m kql_training_data.cli identify \
    --sources sources/analytics_rules/Azure-Sentinel \
    --output identified-queries/analytics_rules/Azure-Sentinel
```

## Microsoft Documentation

These repositories contain official KQL documentation and grammar specifications.

| Resource | Repository | Key Paths |
|----------|------------|-----------|
| KQL Grammar | [microsoft/Kusto-Query-Language](https://github.com/microsoft/Kusto-Query-Language) | `src/`, `grammar/` |
| Data Explorer Docs | [MicrosoftDocs/dataexplorer-docs](https://github.com/MicrosoftDocs/dataexplorer-docs) | `data-explorer/kusto/query/` |
| Azure Monitor Docs | [MicrosoftDocs/azure-monitor-docs](https://github.com/MicrosoftDocs/azure-monitor-docs) | `articles/azure-monitor/logs/`, `articles/azure-monitor/reference/` |

### Setting Up Documentation References

```bash
# Add documentation submodules
git submodule add https://github.com/microsoft/Kusto-Query-Language.git Kusto-Query-Language
git submodule add https://github.com/MicrosoftDocs/dataexplorer-docs.git microsoft-docs/dataexplorer-docs
git submodule add https://github.com/MicrosoftDocs/azure-monitor-docs.git microsoft-docs/azure-monitor-docs

# Create convenient symlinks
ln -s microsoft-docs/dataexplorer-docs/data-explorer/kusto/query microsoft-docs-query
ln -s microsoft-docs/azure-monitor-docs/articles/azure-monitor/reference table-docs
```

## Analytics Rules Sources

Community and official repositories containing Azure Sentinel analytics rules.

| Repository | URL | Description |
|------------|-----|-------------|
| Azure-Sentinel | https://github.com/Azure/Azure-Sentinel.git | Official Microsoft Sentinel content |
| AzSentinelQueries | https://github.com/f-bader/AzSentinelQueries.git | Community queries by Fabian Bader |
| DCSecurityOperations | https://github.com/DanielChronlund/DCSecurityOperations.git | Daniel Chronlund's security queries |
| sentinelascode | https://github.com/javiersoriano/sentinelascode.git | Javier Soriano's Sentinel as Code |
| austin-lai-templates | https://github.com/austin-lai/Collection-of-AzureSentinel-AnalyticsRules-Template.git | Analytics rule templates |
| MSSAPSCA1-Azure_Sentinel | https://github.com/MSSAPSCA1/Azure_Sentinel.git | Additional Sentinel rules |

## KQL Query Sources

Repositories containing standalone KQL queries for threat hunting and security operations.

| Repository | URL | Description |
|------------|-----|-------------|
| Sentinel-Queries | https://github.com/reprise99/Sentinel-Queries.git | Comprehensive Sentinel query collection |
| KQL | https://github.com/LearningKijo/KQL.git | KQL learning resources and examples |
| KQL-threat-hunting-queries | https://github.com/cyb3rmik3/KQL-threat-hunting-queries.git | Threat hunting focused queries |

## Quick Setup Script

To set up all query sources at once:

```bash
#!/bin/bash
# setup-sources.sh

mkdir -p sources/analytics_rules sources/kql_queries

# Analytics rules
git submodule add https://github.com/Azure/Azure-Sentinel.git sources/analytics_rules/Azure-Sentinel
git submodule add https://github.com/f-bader/AzSentinelQueries.git sources/analytics_rules/AzSentinelQueries
git submodule add https://github.com/DanielChronlund/DCSecurityOperations.git sources/analytics_rules/DCSecurityOperations

# KQL queries
git submodule add https://github.com/reprise99/Sentinel-Queries.git sources/kql_queries/Sentinel-Queries
git submodule add https://github.com/LearningKijo/KQL.git sources/kql_queries/KQL
git submodule add https://github.com/cyb3rmik3/KQL-threat-hunting-queries.git sources/kql_queries/KQL-threat-hunting-queries

# Documentation (optional)
git submodule add https://github.com/microsoft/Kusto-Query-Language.git Kusto-Query-Language

echo "Submodules added. Run 'git submodule update --init --recursive' to fetch content."
```
