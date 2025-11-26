"""CLI entry point for kql-training-data"""

import argparse
import os
from pathlib import Path
from typing import List, Dict, Any
import yaml

from .parsers import KQLParser, YAMLParser, JSONParser, MarkdownParser
from .utils import generate_uid, write_query_yaml, create_output_path


def should_exclude_path(path: str, exclude_patterns: List[str]) -> bool:
    """
    Check if a path should be excluded based on patterns.

    Args:
        path: Path to check
        exclude_patterns: List of patterns to exclude (e.g., ['.git', '.github', 'node_modules'])

    Returns:
        True if path should be excluded
    """
    path_parts = Path(path).parts

    for pattern in exclude_patterns:
        # Check if any part of the path matches the exclusion pattern
        for part in path_parts:
            if part == pattern or part.startswith(pattern):
                return True

    return False


def scan_directory(directory: str, extensions: List[str], exclude_patterns: List[str] = None) -> List[str]:
    """
    Recursively scan directory for files with given extensions.

    Args:
        directory: Root directory to scan
        extensions: List of file extensions (e.g., ['.kql', '.yaml', '.json'])
        exclude_patterns: List of directory/file patterns to exclude (e.g., ['.git', '.github'])

    Returns:
        List of file paths
    """
    if exclude_patterns is None:
        exclude_patterns = []

    files = []
    for root, dirnames, filenames in os.walk(directory):
        # Filter out excluded directories to prevent os.walk from descending into them
        dirnames[:] = [d for d in dirnames if not should_exclude_path(os.path.join(root, d), exclude_patterns)]

        # Check if current root should be excluded
        if should_exclude_path(root, exclude_patterns):
            continue

        for filename in filenames:
            file_path = os.path.join(root, filename)

            # Skip excluded files
            if should_exclude_path(file_path, exclude_patterns):
                continue

            file_ext = os.path.splitext(filename)[1].lower()
            if file_ext in extensions:
                files.append(file_path)

    return files


def process_file(file_path: str, parser_class) -> List[Dict[str, Any]]:
    """
    Process a single file using the specified parser.

    Args:
        file_path: Path to the file
        parser_class: Parser class to use

    Returns:
        List of query data dictionaries
    """
    try:
        return parser_class.parse_file(file_path)
    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return []


def query_identification(args):
    """
    Execute the query-identification subcommand.

    Args:
        args: Parsed command-line arguments
    """
    sources_root = args.sources
    output_root = args.output
    exclude_patterns = args.exclude if hasattr(args, 'exclude') and args.exclude else []

    print(f"Scanning for queries in: {sources_root}")
    print(f"Output directory: {output_root}")
    if exclude_patterns:
        print(f"Excluding patterns: {', '.join(exclude_patterns)}")

    # Define file type mappings
    file_parsers = {
        '.kql': KQLParser,
        '.csl': KQLParser,
        '.txt': KQLParser,
        '.yaml': YAMLParser,
        '.yml': YAMLParser,
        '.json': JSONParser,
        '.md': MarkdownParser,
    }

    total_queries = 0
    total_files = 0

    # Process each file type
    for extension, parser_class in file_parsers.items():
        files = scan_directory(sources_root, [extension], exclude_patterns)
        print(f"\nFound {len(files)} {extension} files")

        for file_path in files:
            queries = process_file(file_path, parser_class)

            if queries:
                total_files += 1

            for query_data in queries:
                # Generate UID from query content
                uid = generate_uid(query_data['query'])

                # Create output path mirroring source structure
                output_path = create_output_path(
                    file_path,
                    uid,
                    sources_root,
                    output_root
                )

                # Write query YAML file
                write_query_yaml(output_path, query_data)

                total_queries += 1

                if args.verbose:
                    print(f"  Extracted query from {file_path} -> {output_path.name}")

    print(f"\n{'='*60}")
    print(f"Query identification complete!")
    print(f"  Files processed: {total_files}")
    print(f"  Queries extracted: {total_queries}")
    print(f"  Output location: {output_root}")
    print(f"{'='*60}")


def query_validation(args):
    """
    Execute the query-validation subcommand.

    Args:
        args: Parsed command-line arguments
    """
    from .validator_subprocess import QueryValidator
    from .utils.output import write_query_yaml

    input_path = args.input
    output_path = args.output
    output_report = args.output_report
    with_semantics = args.with_semantics
    schema_file = args.schema if hasattr(args, 'schema') else None
    schema_dir = args.schema_dir if hasattr(args, 'schema_dir') else None

    print(f"Validating queries in: {input_path}")
    print(f"Output directory: {output_path}")
    if output_report:
        print(f"Report will be saved to: {output_report}")
    if with_semantics and schema_dir:
        print(f"Using schema directory: {schema_dir}")
    elif with_semantics and schema_file:
        print(f"Using schema file: {schema_file}")
    elif with_semantics:
        print("Warning: --with-semantics specified but no schema file or directory provided")

    # Initialize validator
    try:
        validator = QueryValidator()
        print("✓ Kusto.Language validator initialized")
    except Exception as e:
        print(f"Error initializing validator: {e}")
        print("Make sure the Kusto.Language library is built.")
        return

    # Find all YAML files
    yaml_files = []
    if os.path.isfile(input_path):
        yaml_files = [input_path]
    else:
        for root, dirs, files in os.walk(input_path):
            for filename in files:
                if filename.endswith(('.yaml', '.yml')):
                    yaml_files.append(os.path.join(root, filename))

    print(f"\nFound {len(yaml_files)} YAML files to validate\n")

    # Process each YAML file
    results = []
    valid_count = 0
    invalid_count = 0
    error_count = 0
    processed_count = 0

    for idx, yaml_file in enumerate(yaml_files, 1):
        try:
            # Progress indicator
            progress = f"[{idx}/{len(yaml_files)}]"
            print(f"{progress} Processing {os.path.basename(yaml_file)}...", end='', flush=True)

            # Read YAML file
            with open(yaml_file, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)

            # Extract query
            query_text = data.get('query', '')
            if not query_text:
                print(f" ⊘ Skipped (no query field)")
                continue

            # Validate query
            validation_result = validator.validate_query(query_text, with_semantics=with_semantics, schema_file=schema_file, schema_dir=schema_dir)

            # Normalize keys from camelCase to snake_case for consistency
            is_valid = validation_result.get('is_valid') or validation_result.get('isValid', False)
            diagnostics = validation_result.get('diagnostics', [])
            metadata = validation_result.get('metadata', {})

            # Normalize metadata keys
            syntax_nodes_count = metadata.get('syntax_nodes_count') or metadata.get('syntaxNodesCount', 0)
            has_syntax_errors = metadata.get('has_syntax_errors') or metadata.get('hasSyntaxErrors', False)
            has_semantic_errors = metadata.get('has_semantic_errors') or metadata.get('hasSemanticErrors', False)
            with_semantics_flag = metadata.get('with_semantics') or metadata.get('withSemantics', False)
            tables = metadata.get('tables', [])
            columns = metadata.get('columns', [])
            functions = metadata.get('functions', [])
            timestamp_references = metadata.get('timestamp_references') or metadata.get('timestampReferences', [])

            # Track statistics
            if is_valid:
                valid_count += 1
                status = '✓'
            else:
                invalid_count += 1
                status = '✗'

            # Add validation metadata to data
            data['validation'] = {
                'is_valid': is_valid,
                'diagnostics': diagnostics,
                'syntax_nodes_count': syntax_nodes_count,
                'has_syntax_errors': has_syntax_errors,
                'has_semantic_errors': has_semantic_errors,
                'with_semantics': with_semantics_flag,
                'tables': tables,
                'columns': columns,
                'functions': functions,
                'timestamp_references': timestamp_references
            }

            # Create output path mirroring input structure
            input_path_obj = Path(input_path)
            yaml_file_obj = Path(yaml_file)

            if input_path_obj.is_file():
                # Single file mode - write to output directory with same filename
                output_file = Path(output_path) / yaml_file_obj.name
                output_file.parent.mkdir(parents=True, exist_ok=True)
            else:
                # Directory mode - mirror structure
                try:
                    relative_path = yaml_file_obj.relative_to(input_path_obj)
                except ValueError:
                    relative_path = yaml_file_obj.name

                output_file = Path(output_path) / relative_path
                output_file.parent.mkdir(parents=True, exist_ok=True)

            # Write validated YAML file to output
            write_query_yaml(output_file, data)

            # Prepare result for report
            result = {
                'file': yaml_file,
                'output_file': str(output_file),
                'source': data.get('source', ''),
                'type': data.get('type', ''),
                'is_valid': is_valid,
                'diagnostics': diagnostics,
                'metadata': {
                    'syntax_nodes_count': syntax_nodes_count,
                    'has_syntax_errors': has_syntax_errors,
                    'has_semantic_errors': has_semantic_errors,
                    'tables': tables,
                    'columns': columns,
                    'functions': functions,
                    'timestamp_references': timestamp_references
                }
            }
            results.append(result)

            processed_count += 1

            # Print status
            if args.verbose:
                print(f" {status} ({len(diagnostics)} diagnostics, {syntax_nodes_count} nodes)")
            else:
                print(f" {status}")

        except Exception as e:
            error_count += 1
            print(f" ✗ Error: {e}")

    # Print summary
    print(f"\n{'='*60}")
    print(f"Query validation complete!")
    print(f"  Files processed: {processed_count}")
    print(f"  Valid queries: {valid_count}")
    print(f"  Invalid queries: {invalid_count}")
    print(f"  Errors: {error_count}")
    print(f"  Output location: {output_path}")

    # Generate report if requested
    if output_report:
        _generate_validation_report(results, output_report, args)
        print(f"  Report saved: {output_report}")

    print(f"{'='*60}")


def _generate_validation_report(results: List[Dict[str, Any]], output_path: str, args):
    """Generate a validation report in the requested format."""
    output_format = args.format

    if output_format == 'json':
        import json
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2)

    elif output_format == 'csv':
        import csv
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['file', 'source', 'type', 'is_valid', 'diagnostic_count',
                           'syntax_nodes', 'has_syntax_errors', 'has_semantic_errors'])

            for result in results:
                writer.writerow([
                    result['file'],
                    result['source'],
                    result['type'],
                    result['is_valid'],
                    len(result['diagnostics']),
                    result['metadata']['syntax_nodes_count'],
                    result['metadata']['has_syntax_errors'],
                    result['metadata']['has_semantic_errors']
                ])

    elif output_format == 'markdown':
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# KQL Query Validation Report\n\n")

            # Summary
            valid = sum(1 for r in results if r['is_valid'])
            invalid = len(results) - valid
            f.write(f"**Total Queries:** {len(results)}  \n")
            f.write(f"**Valid:** {valid}  \n")
            f.write(f"**Invalid:** {invalid}  \n\n")

            # Invalid queries
            if invalid > 0:
                f.write("## Invalid Queries\n\n")
                for result in results:
                    if not result['is_valid']:
                        f.write(f"### {os.path.basename(result['file'])}\n\n")
                        f.write(f"**Source:** `{result['source']}`  \n")
                        f.write(f"**Diagnostics:**\n\n")
                        for diag in result['diagnostics']:
                            f.write(f"- **{diag['severity']}**: {diag['message']}\n")
                        f.write("\n")


def generate_query_command(args):
    """
    Execute the generate-query subcommand.

    Args:
        args: Parsed command-line arguments
    """
    from .generator import QueryGenerator
    from pathlib import Path

    count = args.count
    output_dir = Path(args.output)
    framework_path = Path(args.framework_path) if args.framework_path else None
    schema_dir = Path(args.schema_dir) if args.schema_dir else None
    llm_url = args.llm_url
    llm_timeout = args.llm_timeout

    print(f"KQL Training Data Generator")
    print(f"=" * 50)
    print(f"Target count: {count}")
    print(f"Output directory: {output_dir}")
    print(f"LLM URL: {llm_url}")
    if framework_path:
        print(f"Framework path: {framework_path}")
    if schema_dir:
        print(f"Schema directory: {schema_dir}")
    print()

    try:
        generator = QueryGenerator(
            framework_path=framework_path,
            llm_base_url=llm_url,
            llm_timeout=llm_timeout
        )

        examples = generator.generate_examples(
            count=count,
            output_dir=output_dir,
            schema_dir=schema_dir
        )

        if examples and args.verbose:
            print("\n" + "=" * 50)
            print("Generated Examples Preview:")
            print("=" * 50)
            for i, ex in enumerate(examples[:3], 1):
                print(f"\n--- Example {i} ---")
                print(f"Instruction: {ex.instruction}")
                print(f"Query:\n{ex.query}")
                print(f"Primitives: {', '.join(ex.primitives_used)}")

    except Exception as e:
        print(f"Error during generation: {e}")
        import traceback
        traceback.print_exc()


def pull_schemas_command(args):
    """
    Execute the pull-schemas subcommand.

    Args:
        args: Parsed command-line arguments
    """
    from .pull_schemas import pull_schemas

    table_docs_path = Path(args.table_docs)
    schemas_root = Path(args.output)
    force = args.force
    max_tables = args.max_tables

    if not table_docs_path.exists():
        print(f"Error: table-docs path not found: {table_docs_path}")
        return

    print(f"Pulling schemas from Microsoft Learn...")
    print(f"Table docs path: {table_docs_path}")
    print(f"Output directory: {schemas_root}")
    if force:
        print("Force mode: Re-downloading all tables")
    if max_tables:
        print(f"Max tables: {max_tables}")
    print()

    try:
        stats = pull_schemas(
            table_docs_path=table_docs_path,
            schemas_root=schemas_root,
            force=force,
            max_tables=max_tables
        )
    except Exception as e:
        print(f"Error during schema collection: {e}")
        import traceback
        traceback.print_exc()


def main():
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        prog='kql-training-data',
        description='KQL Training Data Generator - Extract and process KQL queries for model training'
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # query-identification subcommand
    query_id_parser = subparsers.add_parser(
        'query-identification',
        help='Identify and extract KQL queries from source files'
    )
    query_id_parser.add_argument(
        '--sources',
        type=str,
        default='./sources',
        help='Source directory containing KQL files (default: ./sources)'
    )
    query_id_parser.add_argument(
        '--output',
        type=str,
        default='./identified-queries',
        help='Output directory for extracted queries (default: ./identified-queries)'
    )
    query_id_parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose output'
    )
    query_id_parser.add_argument(
        '--exclude',
        type=str,
        nargs='*',
        default=['.git', '.github', '.script', 'node_modules', '.vscode', '.idea'],
        help='Directory/file patterns to exclude (default: .git .github .script node_modules .vscode .idea)'
    )
    query_id_parser.set_defaults(func=query_identification)

    # query-validation subcommand
    query_val_parser = subparsers.add_parser(
        'query-validation',
        help='Validate KQL queries using Kusto.Language library'
    )
    query_val_parser.add_argument(
        '--input',
        type=str,
        default='./identified-queries',
        help='Input directory or file containing query YAML files (default: ./identified-queries)'
    )
    query_val_parser.add_argument(
        '--output',
        type=str,
        default='./validated-queries',
        help='Output directory for validated query YAML files (default: ./validated-queries)'
    )
    query_val_parser.add_argument(
        '--output-report',
        type=str,
        help='Path to save validation report'
    )
    query_val_parser.add_argument(
        '--with-semantics',
        action='store_true',
        help='Perform semantic analysis (requires schema)'
    )
    query_val_parser.add_argument(
        '--schema',
        type=str,
        help='Path to schema file (.csl format) for semantic analysis'
    )
    query_val_parser.add_argument(
        '--schema-dir',
        type=str,
        help='Path to directory containing .csl schema files for semantic analysis'
    )
    query_val_parser.add_argument(
        '--format',
        type=str,
        choices=['json', 'csv', 'markdown'],
        default='json',
        help='Report output format (default: json)'
    )
    query_val_parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose output'
    )
    query_val_parser.set_defaults(func=query_validation)

    # pull-schemas subcommand
    pull_schemas_parser = subparsers.add_parser(
        'pull-schemas',
        help='Pull Azure Monitor table schemas from Microsoft Learn'
    )
    pull_schemas_parser.add_argument(
        '--table-docs',
        type=str,
        default='./table-docs',
        help='Path to table-docs directory (default: ./table-docs)'
    )
    pull_schemas_parser.add_argument(
        '--output',
        type=str,
        default='./schemas',
        help='Output directory for schemas (default: ./schemas)'
    )
    pull_schemas_parser.add_argument(
        '--force',
        action='store_true',
        help='Force re-download even if schemas are fresh (< 30 days old)'
    )
    pull_schemas_parser.add_argument(
        '--max-tables',
        type=int,
        help='Maximum number of tables to process (for testing)'
    )
    pull_schemas_parser.set_defaults(func=pull_schemas_command)

    # process-documentation subcommand
    process_docs_parser = subparsers.add_parser(
        'process-documentation',
        help='Process KQL documentation files into structured JSON using LLM'
    )
    process_docs_parser.add_argument(
        '--input',
        type=str,
        default='./sources/microsoft-docs-query',
        help='Input directory containing KQL documentation (default: ./sources/microsoft-docs-query)'
    )
    process_docs_parser.add_argument(
        '--output',
        type=str,
        default='./processed-kql-docs',
        help='Output directory for processed documentation (default: ./processed-kql-docs)'
    )
    process_docs_parser.add_argument(
        '--llm-url',
        type=str,
        default='http://localhost:1234',
        help='Base URL for LMStudio API (default: http://localhost:1234)'
    )
    process_docs_parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose output'
    )
    # Import here to avoid circular imports
    from .process_documentation import process_documentation_command
    process_docs_parser.set_defaults(func=process_documentation_command)

    # generate-query subcommand
    generate_query_parser = subparsers.add_parser(
        'generate-query',
        help='Generate KQL training data (queries with natural language instructions)'
    )
    generate_query_parser.add_argument(
        '--count',
        type=int,
        default=10,
        help='Number of training examples to generate (default: 10)'
    )
    generate_query_parser.add_argument(
        '--output',
        type=str,
        default='./primitives-framework/generated',
        help='Output directory for generated training data (default: ./primitives-framework/generated)'
    )
    generate_query_parser.add_argument(
        '--framework-path',
        type=str,
        help='Path to primitives-framework directory (default: auto-detect)'
    )
    generate_query_parser.add_argument(
        '--schema-dir',
        type=str,
        help='Directory containing CSL schema files for validation (default: primitives-framework/schemas/csl)'
    )
    generate_query_parser.add_argument(
        '--llm-url',
        type=str,
        default='http://localhost:1234',
        help='Base URL for LMStudio API (default: http://localhost:1234)'
    )
    generate_query_parser.add_argument(
        '--llm-timeout',
        type=int,
        default=120,
        help='Timeout for LLM requests in seconds (default: 120)'
    )
    generate_query_parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose output'
    )
    generate_query_parser.set_defaults(func=generate_query_command)

    # Parse arguments
    args = parser.parse_args()

    if not hasattr(args, 'func'):
        parser.print_help()
        return

    # Execute the selected subcommand
    args.func(args)


if __name__ == '__main__':
    main()
