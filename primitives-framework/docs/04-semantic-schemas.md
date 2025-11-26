# Semantic Schemas

Semantic schemas bridge the gap between technical table schemas (CSL) and query generation by capturing domain knowledge, semantic concepts, and common patterns.

## Purpose

**Problem**: Technical schemas tell us column names and types, but not:
- Which columns represent "users" or "events"
- What "success" vs "failure" means for this table
- Common grouping dimensions for aggregations
- Realistic value patterns (emails, IPs, GUIDs)

**Solution**: Semantic schemas capture domain knowledge to enable intelligent query generation.

## Schema Structure

### Basic Metadata

```json
{
  "table": "SigninLogs",
  "csl_schema": "csl/signinlogs.csl",
  "description": "Azure AD sign-in events including authentication, risk, and location data"
}
```

- `table`: Table name
- `csl_schema`: Relative path to CSL schema file
- `description`: Brief table purpose

### Temporal Section

```json
{
  "temporal": {
    "primary_timestamp": "TimeGenerated",
    "normalization_required": false,
    "description": "When the sign-in was initiated"
  }
}
```

**Purpose**: Identifies the primary temporal column for time-based filtering.

**Fields**:
- `primary_timestamp`: Column name used for `ago()`, `bin()`, time windows (always `TimeGenerated` for consistency)
- `normalization_required`: Boolean indicating if timestamp normalization is needed for cross-platform compatibility
- `description`: What this timestamp represents

#### Platform Normalization Flag

For tables that originate from Microsoft Defender XDR, there's a platform difference:
- **Defender XDR Advanced Hunting**: Uses `Timestamp` as the datetime column
- **Log Analytics / Sentinel**: Uses `TimeGenerated` as the datetime column

For these tables, set `normalization_required: true`:

```json
{
  "temporal": {
    "primary_timestamp": "TimeGenerated",
    "normalization_required": true,
    "description": "When the event was recorded by MDE agent"
  }
}
```

**How it works**:
1. Generator checks `normalization_required` flag when selecting a table
2. If `true`, generator applies the `extend.platform.timestamp_normalize` primitive as the first operator
3. This prepends `| extend TimeGenerated = coalesce(TimeGenerated, Timestamp)` to the query
4. All subsequent temporal filtering uses `TimeGenerated`

**Tables Requiring Normalization** (`normalization_required: true`):
- DeviceEvents, DeviceProcessEvents, DeviceNetworkEvents, DeviceFileEvents
- DeviceRegistryEvents, DeviceImageLoadEvents, DeviceLogonEvents
- DeviceInfo, DeviceNetworkInfo, DeviceTvmSoftwareInventory
- CloudAppEvents, EmailEvents, EmailAttachmentInfo, EmailUrlInfo
- IdentityLogonEvents, IdentityQueryEvents, IdentityDirectoryEvents
- AlertInfo, AlertEvidence, and other Defender XDR tables

**Tables NOT Requiring Normalization** (`normalization_required: false`):
- SigninLogs, AADNonInteractiveUserSignInLogs, AuditLogs, AADRiskyUsers
- IdentityInfo, SecurityEvent, Syslog
- All native Log Analytics tables

### Dimensions Section

```json
{
  "dimensions": [
    {
      "column": "UserPrincipalName",
      "type": "string",
      "pattern": "email",
      "cardinality": "high",
      "role": "primary_identity",
      "description": "User identity in UPN format"
    }
  ]
}
```

**Purpose**: Defines primary grouping/filtering dimensions and their characteristics.

**Fields**:
- `column`: Column name
- `type`: KQL type (string, int, long, real, datetime, bool, guid, dynamic)
- `pattern`: Data pattern for test generation
  - `email`: user@domain.com
  - `ipv4`: 192.168.1.1
  - `ipv6`: 2001:db8::1
  - `guid`: 00000000-0000-0000-0000-000000000000
  - `fqdn`: server.domain.com
  - `string`: Generic string
  - `numeric`: Generic number
- `cardinality`: Uniqueness level
  - `low`: Few distinct values (10-100)
  - `medium`: Moderate distinct values (100-10,000)
  - `high`: Many distinct values (10,000+)
- `role`: Semantic purpose
  - `primary_identity`: Main user/entity identifier
  - `secondary_identity`: Additional identity field
  - `source`: Origin (IP, location, device)
  - `target`: Destination (app, resource)
  - `category`: Classification dimension
- `description`: Human-readable explanation

### Semantic Values Section

```json
{
  "semantic_values": {
    "ResultType": {
      "column": "ResultType",
      "value_type": "error_code",
      "known_values": {
        "0": {"meaning": "Success", "category": "success"},
        "50074": {"meaning": "MFA challenge failed", "category": "auth_failure"}
      },
      "success_condition": "ResultType == '0'",
      "failure_condition": "ResultType != '0'",
      "extensible": true,
      "extensibility_note": "Additional error codes can be added as discovered."
    }
  }
}
```

**Purpose**: Documents semantic meaning of specific column values, especially status codes and categorical values.

**Fields**:
- `column`: Column name
- `value_type`: Type of values
  - `error_code`: Numeric/string error codes
  - `categorical`: Enumerated categories
  - `boolean`: True/false semantics
  - `status`: Status indicators
- `known_values`: Dictionary of value → meaning
  - `meaning`: Human-readable description
  - `category`: Optional grouping (success, failure, info, etc.)
- `success_condition`: KQL filter for "success" interpretation
- `failure_condition`: KQL filter for "failure" interpretation
- `extensible`: Boolean indicating if more values can be added
- `extensibility_note`: Explains what extensibility means for this field

### Semantic Concepts Section

```json
{
  "semantic_concepts": {
    "authentication_failure": {
      "description": "Any sign-in failure",
      "filter": "ResultType != '0'"
    },
    "risky_signin": {
      "description": "High-risk sign-in attempt",
      "filter": "RiskLevel == 'high' or RiskState == 'atRisk'"
    }
  }
}
```

**Purpose**: Defines common query patterns and domain concepts as reusable filters.

**Fields**:
- Concept name (key): Identifier for the concept
- `description`: What this concept represents
- `filter`: KQL filter expression implementing the concept

**Usage**: Query templates can reference concepts by name instead of hardcoding filters.

### Column Groups Section

```json
{
  "column_groups": {
    "identity": ["UserPrincipalName", "UserId", "UserDisplayName"],
    "authentication": ["ResultType", "ResultDescription", "AuthenticationMethodsUsed"],
    "location": ["IPAddress", "Location", "LocationDetails"],
    "risk": ["RiskLevel", "RiskState", "RiskDetail"]
  }
}
```

**Purpose**: Groups related columns by semantic area for query generation.

**Usage**:
- Helps select which columns to project together
- Identifies related fields for extend operations
- Suggests meaningful column combinations

### Dynamic Columns Section

```json
{
  "dynamic_columns": {
    "DeviceDetail": {
      "type": "dynamic",
      "common_fields": ["deviceId", "operatingSystem", "browser", "isCompliant", "isManaged"],
      "description": "Device context for the sign-in"
    }
  }
}
```

**Purpose**: Documents dynamic (JSON) columns for extraction primitives.

**Fields**:
- `type`: Always "dynamic"
- `common_fields`: Frequently accessed fields within the column
- `description`: What this dynamic column contains

**Usage**: Guides selection of platform extraction primitives (e.g., `extend.platform.extract_device_detail`).

## Usage in Query Generation

### 1. Platform Normalization Check

Before applying any primitives, check if the table requires platform normalization:

```python
def should_normalize_timestamp(semantic_schema):
    """Check if table needs timestamp normalization for Log Analytics"""
    temporal = semantic_schema.get("temporal", {})
    return temporal.get("normalization_required", False)

# In generator:
if should_normalize_timestamp(schema):
    # Apply extend.platform.timestamp_normalize primitive first
    query_parts.append("| extend TimeGenerated = coalesce(TimeGenerated, Timestamp)")
```

**Query Generation Order**:
1. Table name
2. **Platform normalization** (if `normalization_required: true`)
3. Temporal filtering (`where TimeGenerated >= ago(...)`)
4. Other filters, extends, aggregations
5. Final ordering/projection

**Example - XDR Query Normalized for Log Analytics**:
```kql
// Generated query for DeviceEvents (normalization_required: true)
DeviceEvents
| extend TimeGenerated = coalesce(TimeGenerated, Timestamp)
| where TimeGenerated > ago(7d)
| where ActionType == "AntivirusDetection"
| summarize count() by DeviceName
```

### 2. Template Binding

Semantic schemas provide slot bindings for query templates:

```json
{
  "template": "Count events by dimension",
  "bindings": {
    "time_col": "${semantic.temporal.primary_timestamp}",
    "group_col": "${semantic.dimensions[role=primary_identity].column}",
    "duration": "1h"
  }
}
```

### 3. Concept-Based Filtering

Reference semantic concepts instead of raw filters:

```json
{
  "instruction": "Find risky sign-ins in last 24 hours",
  "uses_concept": "risky_signin",
  "expands_to": "SigninLogs | where TimeGenerated >= ago(24h) | where RiskLevel == 'high' or RiskState == 'atRisk'"
}
```

### 4. Pattern-Based Test Data

Generate realistic test queries using patterns:

```python
# Generate test query with realistic UPN
dimension = semantic["dimensions"].find(pattern="email")
test_upn = generate_test_email()  # user123@contoso.com
query = f"SigninLogs | where {dimension.column} == '{test_upn}'"
```

### 5. Column Group Selection

Select related columns for projections:

```python
# Include all authentication-related columns
auth_cols = semantic["column_groups"]["authentication"]
query = f"SigninLogs | project TimeGenerated, UserPrincipalName, {', '.join(auth_cols)}"
```

## File Naming Convention

- **CSL schemas**: `primitives-framework/schemas/csl/<tablename>.csl`
- **Semantic schemas**: `primitives-framework/schemas/semantic/<tablename>.json`

Table names are lowercase in filenames.

## Validation

Semantic schemas should be validated against:
1. **CSL schema**: All referenced columns exist
2. **Example queries**: Semantic concepts match real query patterns
3. **JSON schema**: Structure conforms to semantic schema specification

## Creating New Semantic Schemas

1. Start with the template: `templates/semantic-schema-template.json`
2. Set `table` and `csl_schema` paths
3. Determine `normalization_required`:
   - `true` for Defender XDR tables (Device*, Cloud*, Email*, Identity*, Alert*)
   - `false` for native Log Analytics tables (SigninLogs, AuditLogs, SecurityEvent, etc.)
4. Document key dimensions with their patterns and roles
5. Add semantic values for status/error columns
6. Define semantic concepts for common filter patterns
7. Group related columns
8. Document dynamic columns with common fields

## Evolution

Semantic schemas evolve as we discover:
- New semantic concepts from real queries
- Additional known values for semantic_values
- Better understanding of column relationships
- Complex patterns in dynamic columns

The `extensible` flag indicates areas expected to grow over time.

---

Semantic schemas are the bridge between technical structure and semantic understanding, enabling intelligent query generation from primitives.
