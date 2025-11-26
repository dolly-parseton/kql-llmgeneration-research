"""Output formatting and file writing utilities"""

import os
from pathlib import Path
from typing import Dict, Any
import yaml


def create_output_path(source_path: str, uid: str, sources_root: str, output_root: str) -> Path:
    """
    Create output path mirroring the source folder structure.

    Args:
        source_path: Original source file path
        uid: Unique identifier for the query
        sources_root: Root directory of source files
        output_root: Root directory for output files

    Returns:
        Path object for the output file
    """
    # Get relative path from sources root
    source_path_obj = Path(source_path)
    sources_root_obj = Path(sources_root)

    try:
        relative_path = source_path_obj.relative_to(sources_root_obj)
    except ValueError:
        # If source_path is not relative to sources_root, use the full path structure
        relative_path = source_path_obj

    # Create output directory structure
    output_dir = Path(output_root) / relative_path.parent
    output_dir.mkdir(parents=True, exist_ok=True)

    # Create output file path with UID as filename
    output_file = output_dir / f"{uid}.yaml"

    return output_file


class LiteralString(str):
    """String subclass to represent literal block style strings in YAML"""
    pass


def literal_str_representer(dumper, data):
    """Represent strings using literal block style (|-)"""
    # For block scalars, we need to indicate that this scalar MUST use block style
    return dumper.represent_scalar('tag:yaml.org,2002:str', data, style='|')


class CustomDumper(yaml.SafeDumper):
    """Custom YAML dumper that uses literal block style for multiline strings"""

    def choose_scalar_style(self):
        """Override to respect explicitly requested block styles"""
        # If an explicit style was requested (like '|'), use it
        if self.event.style:
            return self.event.style
        # Otherwise use the default logic
        return super().choose_scalar_style()


# Register the representer
CustomDumper.add_representer(LiteralString, literal_str_representer)


def write_query_yaml(output_path: Path, data: Dict[str, Any]) -> None:
    """
    Write query data to YAML file with proper multiline formatting.

    Args:
        output_path: Path where the YAML file should be written
        data: Dictionary containing query data (source, type, query, metadata)
    """
    # Convert query field to LiteralString to force block style
    if 'query' in data and isinstance(data['query'], str):
        data['query'] = LiteralString(data['query'])

    with open(output_path, 'w', encoding='utf-8') as f:
        yaml.dump(
            data,
            f,
            Dumper=CustomDumper,
            default_flow_style=False,
            sort_keys=False,
            allow_unicode=True,
            width=float('inf'),  # Prevent line wrapping
            default_style=None   # Allow block styles
        )
