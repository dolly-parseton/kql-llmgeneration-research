"""Pull Azure Monitor table schemas from Microsoft Learn documentation"""

import json
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from bs4 import BeautifulSoup
import html2text
from tqdm import tqdm


# Constants
MANIFEST_VERSION = "1.0"
BASE_URL = "https://learn.microsoft.com/en-us/azure/azure-monitor/reference/tables/"
MAX_RETRIES = 5
INITIAL_BACKOFF = 1.0  # seconds
MAX_BACKOFF = 60.0  # seconds
FRESHNESS_DAYS = 30
REQUEST_DELAY = 0.5  # Base delay between requests


class SchemaManifest:
    """Manages the schema collection manifest"""

    def __init__(self, manifest_path: Path):
        self.manifest_path = manifest_path
        self.data = self._load()

    def _load(self) -> Dict:
        """Load manifest from disk or create new one"""
        if self.manifest_path.exists():
            try:
                with open(self.manifest_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Warning: Could not load manifest: {e}")
                return self._create_empty()
        return self._create_empty()

    def _create_empty(self) -> Dict:
        """Create empty manifest structure"""
        return {
            "version": MANIFEST_VERSION,
            "last_updated": datetime.utcnow().isoformat() + "Z",
            "tables": {}
        }

    def save(self):
        """Save manifest to disk"""
        self.data["last_updated"] = datetime.utcnow().isoformat() + "Z"
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.manifest_path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, indent=2)

    def needs_update(self, table_name: str, force: bool = False) -> bool:
        """Check if a table needs to be updated"""
        if force:
            return True

        if table_name not in self.data["tables"]:
            return True

        entry = self.data["tables"][table_name]
        if entry.get("status") != "complete":
            return True

        # Check freshness
        collected_at_str = entry.get("collected_at")
        if not collected_at_str:
            return True

        try:
            collected_at = datetime.fromisoformat(collected_at_str.replace('Z', '+00:00'))
            age = datetime.now(collected_at.tzinfo) - collected_at
            return age > timedelta(days=FRESHNESS_DAYS)
        except Exception:
            return True

    def add_table(self, table_name: str, url: str, html_path: str, md_path: str, csl_path: str, status: str = "complete"):
        """Add or update a table entry"""
        self.data["tables"][table_name] = {
            "collected_at": datetime.utcnow().isoformat() + "Z",
            "url": url,
            "html_path": html_path,
            "md_path": md_path,
            "csl_path": csl_path,
            "status": status
        }

    def mark_failed(self, table_name: str, error: str):
        """Mark a table as failed"""
        if table_name in self.data["tables"]:
            self.data["tables"][table_name]["status"] = "failed"
            self.data["tables"][table_name]["error"] = error
        else:
            self.data["tables"][table_name] = {
                "collected_at": datetime.utcnow().isoformat() + "Z",
                "status": "failed",
                "error": error
            }


def discover_tables(table_docs_path: Path) -> List[str]:
    """
    Discover all table names from markdown files in table-docs/tables/

    Args:
        table_docs_path: Path to table-docs/tables directory

    Returns:
        List of table names
    """
    table_names = []
    tables_dir = table_docs_path / "tables"

    if not tables_dir.exists():
        raise FileNotFoundError(f"Tables directory not found: {tables_dir}")

    for md_file in tables_dir.glob("*.md"):
        # Table name is the filename without .md extension
        table_name = md_file.stem
        table_names.append(table_name)

    return sorted(table_names)


def fetch_html_with_backoff(url: str, session: requests.Session) -> Tuple[Optional[str], Optional[str]]:
    """
    Fetch HTML content with exponential backoff on errors

    Args:
        url: URL to fetch
        session: Requests session

    Returns:
        Tuple of (html_content, error_message)
    """
    backoff = INITIAL_BACKOFF

    for attempt in range(MAX_RETRIES):
        try:
            response = session.get(url, timeout=30)
            response.raise_for_status()
            return response.text, None

        except requests.exceptions.HTTPError as e:
            if response.status_code == 404:
                return None, f"Page not found (404): {url}"
            elif response.status_code == 429:  # Rate limited
                if attempt < MAX_RETRIES - 1:
                    time.sleep(backoff)
                    backoff = min(backoff * 2, MAX_BACKOFF)
                    continue
                return None, f"Rate limited after {MAX_RETRIES} attempts"
            else:
                return None, f"HTTP error {response.status_code}: {str(e)}"

        except requests.exceptions.RequestException as e:
            if attempt < MAX_RETRIES - 1:
                time.sleep(backoff)
                backoff = min(backoff * 2, MAX_BACKOFF)
                continue
            return None, f"Request failed after {MAX_RETRIES} attempts: {str(e)}"

    return None, f"Failed after {MAX_RETRIES} attempts"


def download_html(table_name: str, output_path: Path, session: requests.Session) -> Tuple[bool, Optional[str]]:
    """
    Download HTML for a single table

    Args:
        table_name: Name of the table
        output_path: Path to save HTML file
        session: Requests session

    Returns:
        Tuple of (success, error_message)
    """
    url = f"{BASE_URL}{table_name.lower()}"
    html_content, error = fetch_html_with_backoff(url, session)

    if html_content:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)
        return True, None

    return False, error


def convert_html_to_markdown(html_path: Path, md_path: Path) -> Tuple[bool, Optional[str]]:
    """
    Convert HTML file to Markdown

    Args:
        html_path: Path to HTML file
        md_path: Path to save Markdown file

    Returns:
        Tuple of (success, error_message)
    """
    try:
        with open(html_path, 'r', encoding='utf-8') as f:
            html_content = f.read()

        # Parse HTML and extract main content
        soup = BeautifulSoup(html_content, 'html.parser')

        # Try to find the main content area
        main_content = soup.find('main') or soup.find('article') or soup.find('body')

        if not main_content:
            return False, "Could not find main content in HTML"

        # Convert to markdown
        h = html2text.HTML2Text()
        h.ignore_links = False
        h.ignore_images = False
        h.body_width = 0  # Don't wrap text

        markdown = h.handle(str(main_content))

        # Save markdown
        md_path.parent.mkdir(parents=True, exist_ok=True)
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(markdown)

        return True, None

    except Exception as e:
        return False, f"Markdown conversion failed: {str(e)}"


def extract_schema_from_markdown(md_path: Path, table_name: str) -> Tuple[Optional[Dict], Optional[str]]:
    """
    Extract schema information from markdown file

    Args:
        md_path: Path to markdown file
        table_name: Name of the table (from filename)

    Returns:
        Tuple of (schema_dict, error_message)
        schema_dict format: {
            "table_name": str,
            "description": str,
            "attributes": dict,
            "columns": [{"name": str, "type": str, "description": str}, ...]
        }
    """
    try:
        with open(md_path, 'r', encoding='utf-8') as f:
            content = f.read()

        lines = content.split('\n')

        # Extract table name from first # heading
        extracted_table_name = None
        for line in lines:
            if line.strip().startswith('# ') and not line.strip().startswith('## '):
                # Extract table name from heading
                extracted_table_name = line.strip()[2:].strip()
                break

        if not extracted_table_name:
            extracted_table_name = table_name  # Fallback to filename

        # Extract description from "In this article" section
        description = ""
        in_article_section = False
        for i, line in enumerate(lines):
            if re.match(r'^##\s+In this article', line.strip(), re.IGNORECASE):
                in_article_section = True
                continue

            if in_article_section:
                # Get next non-empty line as description
                if line.strip() and not line.strip().startswith('#'):
                    description = line.strip()
                    break

        # Extract table attributes
        attributes = {}
        in_attributes_table = False
        attributes_header_found = False

        for i, line in enumerate(lines):
            line_stripped = line.strip()

            # Find "Table attributes" section
            if re.match(r'^##\s+Table attributes', line_stripped, re.IGNORECASE):
                in_attributes_table = True
                continue

            # Skip header line
            if in_attributes_table and not attributes_header_found:
                if '|' in line_stripped and re.search(r'attribute', line_stripped, re.IGNORECASE):
                    continue
                # Skip separator
                elif re.match(r'\|[\s\-:|]+\|', line_stripped) or re.match(r'^[\s\-:|]+$', line_stripped):
                    attributes_header_found = True
                    continue

            # Parse attribute rows
            if in_attributes_table and attributes_header_found:
                # Check if we've left the table
                if line_stripped == '' or '|' not in line_stripped or line_stripped.startswith('##'):
                    break

                parts = [p.strip() for p in line_stripped.split('|')]
                parts = [p for p in parts if p]

                if len(parts) >= 2:
                    attr_name = parts[0].strip('*').strip()
                    attr_value = parts[1].strip()

                    # Remove markdown links
                    attr_value = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', attr_value)

                    # Convert to snake_case key
                    attr_key = attr_name.lower().replace(' ', '_').replace('-', '_')

                    # Convert Yes/No to boolean
                    if attr_value.lower() in ['yes', 'no']:
                        attr_value = attr_value.lower() == 'yes'

                    attributes[attr_key] = attr_value

        # Extract columns
        columns = []
        in_columns_table = False
        columns_header_found = False

        for i, line in enumerate(lines):
            line_stripped = line.strip()

            # Check if this is the Columns section
            if re.match(r'^##\s+Columns', line_stripped, re.IGNORECASE):
                in_columns_table = True
                continue

            # Look for column table header
            if in_columns_table and not columns_header_found:
                if '|' in line_stripped:
                    lower_line = line_stripped.lower()
                    if 'column' in lower_line and 'type' in lower_line and 'description' in lower_line:
                        continue
                # Skip separator
                if re.match(r'\|[\s\-:|]+\|', line_stripped) or re.match(r'^[\s\-:|]+$', line_stripped):
                    columns_header_found = True
                    continue

            # Parse column rows
            if in_columns_table and columns_header_found:
                # Check if we've left the table
                if line_stripped == '' or '|' not in line_stripped or line_stripped.startswith('##'):
                    break

                parts = [p.strip() for p in line_stripped.split('|')]
                parts = [p for p in parts if p]

                if len(parts) >= 2:
                    col_name = parts[0].strip('`').strip()
                    col_type = parts[1].strip('`').strip()
                    col_desc = parts[2].strip() if len(parts) > 2 else ""

                    # Clean up description
                    col_desc = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', col_desc)
                    col_desc = col_desc.replace('"', "'")

                    # Map types
                    col_type = map_type(col_type)

                    columns.append({
                        "name": col_name,
                        "type": col_type,
                        "description": col_desc
                    })

        if not columns:
            return None, "No column schema found in markdown"

        schema = {
            "table_name": extracted_table_name,
            "description": description,
            "attributes": attributes,
            "columns": columns
        }

        return schema, None

    except Exception as e:
        return None, f"Schema extraction failed: {str(e)}"


def map_type(ms_type: str) -> str:
    """
    Map Microsoft Learn type names to CSL types

    Args:
        ms_type: Type from Microsoft Learn docs

    Returns:
        CSL type name
    """
    type_map = {
        'int': 'int',
        'long': 'long',
        'real': 'real',
        'string': 'string',
        'bool': 'bool',
        'boolean': 'bool',
        'datetime': 'datetime',
        'timespan': 'timespan',
        'dynamic': 'dynamic',
        'guid': 'guid',
    }

    ms_type_lower = ms_type.lower().strip()
    return type_map.get(ms_type_lower, 'string')  # Default to string if unknown


def generate_csl_file(schema: Dict, csl_path: Path) -> Tuple[bool, Optional[str]]:
    """
    Generate CSL schema file from schema dictionary

    Args:
        schema: Schema dictionary with table_name, description, attributes, columns
        csl_path: Path to save CSL file

    Returns:
        Tuple of (success, error_message)
    """
    try:
        csl_path.parent.mkdir(parents=True, exist_ok=True)

        table_name = schema['table_name']
        description = schema.get('description', '')
        attributes = schema.get('attributes', {})
        columns = schema['columns']

        with open(csl_path, 'w', encoding='utf-8') as f:
            # Write header comment with table name
            f.write(f"// Schema for {table_name}\n")
            f.write(f"//\n")

            # Write description if available
            if description:
                f.write(f"// Description:\n")
                f.write(f"//   {description}\n")
                f.write(f"//\n")

            # Write table attributes as YAML if available
            if attributes:
                f.write(f"// Table Attributes:\n")
                for key, value in attributes.items():
                    # Format value appropriately
                    if isinstance(value, bool):
                        value_str = str(value).lower()
                    elif isinstance(value, str):
                        value_str = value
                    else:
                        value_str = str(value)

                    f.write(f"//   {key}: {value_str}\n")
                f.write(f"//\n")

            # Write generation metadata
            f.write(f"// Generated from Microsoft Learn documentation\n")
            f.write(f"// Generated at: {datetime.utcnow().isoformat()}Z\n\n")

            # Write table definition
            f.write(f".create-merge table {table_name} (\n")

            # Write columns with descriptions as comments
            for i, col in enumerate(columns):
                col_name = col['name']
                col_type = col['type']
                col_desc = col['description']

                # Add description as comment if available
                if col_desc and col_desc not in ['(No description provided)', '']:
                    f.write(f"    // {col_desc}\n")

                # Add column definition
                comma = ',' if i < len(columns) - 1 else ''
                f.write(f"    {col_name}: {col_type}{comma}\n")

            f.write(")\n")

        return True, None

    except Exception as e:
        return False, f"CSL generation failed: {str(e)}"


def pull_schemas(
    table_docs_path: Path,
    schemas_root: Path,
    force: bool = False,
    max_tables: Optional[int] = None
) -> Dict[str, any]:
    """
    Main function to pull schemas from Microsoft Learn

    Args:
        table_docs_path: Path to table-docs directory
        schemas_root: Path to schemas output directory
        force: Force re-download even if fresh
        max_tables: Maximum number of tables to process (for testing)

    Returns:
        Dictionary with statistics
    """
    # Initialize paths
    manifest_path = schemas_root / "manifest.json"
    html_dir = schemas_root / "html"
    md_dir = schemas_root / "md"
    csl_dir = schemas_root / "csl"

    # Create directories
    for dir_path in [html_dir, md_dir, csl_dir]:
        dir_path.mkdir(parents=True, exist_ok=True)

    # Load manifest
    manifest = SchemaManifest(manifest_path)

    # Discover tables
    print("Discovering tables...")
    table_names = discover_tables(table_docs_path)

    if max_tables:
        table_names = table_names[:max_tables]

    print(f"Found {len(table_names)} tables\n")

    # Filter tables that need updating
    tables_to_process = [
        name for name in table_names
        if manifest.needs_update(name, force)
    ]

    if not tables_to_process:
        print("All tables are up to date!")
        return {"total": len(table_names), "processed": 0, "skipped": len(table_names)}

    print(f"Processing {len(tables_to_process)} tables (skipping {len(table_names) - len(tables_to_process)} fresh tables)\n")

    # Statistics
    stats = {
        "total": len(table_names),
        "processed": 0,
        "skipped": len(table_names) - len(tables_to_process),
        "succeeded": 0,
        "failed": 0,
        "download_failed": 0,
        "conversion_failed": 0,
        "csl_failed": 0
    }

    # Phase 1: Download HTML files sequentially with rate limiting
    print("Phase 1: Downloading HTML pages...")
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (compatible; KQL-TrainingData-Bot/1.0)'
    })

    downloaded_tables = []

    for table_name in tqdm(tables_to_process, desc="Downloading", unit="table"):
        html_path = html_dir / f"{table_name.lower()}.html"

        success, error = download_html(table_name, html_path, session)

        if success:
            downloaded_tables.append((table_name, html_path))
        else:
            manifest.mark_failed(table_name, error or "Download failed")
            stats["download_failed"] += 1
            stats["failed"] += 1

        # Rate limiting delay
        time.sleep(REQUEST_DELAY)

        stats["processed"] += 1

    print(f"\nDownloaded {len(downloaded_tables)} HTML files\n")

    # Phase 2: Convert HTML to Markdown in parallel
    if downloaded_tables:
        print("Phase 2: Converting HTML to Markdown...")

        conversion_tasks = []
        with ThreadPoolExecutor(max_workers=4) as executor:
            for table_name, html_path in downloaded_tables:
                md_path = md_dir / f"{table_name.lower()}.md"
                future = executor.submit(convert_html_to_markdown, html_path, md_path)
                conversion_tasks.append((future, table_name, html_path, md_path))

        converted_tables = []
        for future, table_name, html_path, md_path in tqdm(conversion_tasks, desc="Converting", unit="file"):
            success, error = future.result()

            if success:
                converted_tables.append((table_name, html_path, md_path))
            else:
                manifest.mark_failed(table_name, error or "Markdown conversion failed")
                stats["conversion_failed"] += 1
                stats["failed"] += 1

        print(f"\nConverted {len(converted_tables)} files to Markdown\n")

        # Phase 3: Extract schemas and generate CSL files
        print("Phase 3: Generating CSL schema files...")

        for table_name, html_path, md_path in tqdm(converted_tables, desc="Generating CSL", unit="file"):
            # Extract schema from markdown
            schema, error = extract_schema_from_markdown(md_path, table_name)

            if not schema:
                manifest.mark_failed(table_name, error or "Schema extraction failed")
                stats["csl_failed"] += 1
                stats["failed"] += 1
                continue

            # Use extracted table name (with proper casing) for CSL file
            extracted_table_name = schema['table_name']
            csl_path = csl_dir / f"{table_name.lower()}.csl"

            # Generate CSL file
            success, error = generate_csl_file(schema, csl_path)

            if success:
                # Update manifest (use lowercase filename as key for lookups)
                url = f"{BASE_URL}{table_name.lower()}"
                manifest.add_table(
                    table_name,  # Use lowercase filename as manifest key
                    url,
                    str(html_path.relative_to(schemas_root.parent)),
                    str(md_path.relative_to(schemas_root.parent)),
                    str(csl_path.relative_to(schemas_root.parent)),
                    "complete"
                )
                stats["succeeded"] += 1
            else:
                manifest.mark_failed(table_name, error or "CSL generation failed")
                stats["csl_failed"] += 1
                stats["failed"] += 1

    # Save manifest
    manifest.save()

    print(f"\n{'='*60}")
    print("Schema collection complete!")
    print(f"  Total tables: {stats['total']}")
    print(f"  Processed: {stats['processed']}")
    print(f"  Succeeded: {stats['succeeded']}")
    print(f"  Failed: {stats['failed']}")
    if stats['failed'] > 0:
        print(f"    - Download failures: {stats['download_failed']}")
        print(f"    - Conversion failures: {stats['conversion_failed']}")
        print(f"    - CSL generation failures: {stats['csl_failed']}")
    print(f"  Skipped (fresh): {stats['skipped']}")
    print(f"  Manifest saved: {manifest_path}")
    print(f"{'='*60}")

    return stats
