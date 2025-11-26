"""Documentation processor for KQL reference docs."""

import os
import json
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional
from .llm_client import LLMClient


class DocumentationProcessor:
    """Processes KQL documentation files and organizes them by category."""

    # Directories that should be copied as-is without LLM processing
    COPY_AS_IS_DIRS = ['schema', 'datatypes', 'functions']

    # Category to output directory mapping
    CATEGORY_DIRS = {
        'tabular_operator': 'operators',
        'scalar_function': 'scalar-functions',
        'aggregation_function': 'aggregation-functions',
        'window_function': 'window-functions',
        'plugin': 'plugins',
        'visualization': 'visualizations',
        'other': 'other'
    }

    def __init__(
        self,
        input_dir: str,
        output_dir: str,
        llm_base_url: str = "http://localhost:1234",
        verbose: bool = False
    ):
        """
        Initialize documentation processor.

        Args:
            input_dir: Input directory containing Microsoft docs
            output_dir: Output directory for processed docs
            llm_base_url: Base URL for LMStudio API
            verbose: Enable verbose output
        """
        self.input_dir = Path(input_dir)
        self.output_dir = Path(output_dir)
        self.llm_client = LLMClient(base_url=llm_base_url)
        self.verbose = verbose

        # Statistics
        self.stats = {
            'total_files': 0,
            'processed_files': 0,
            'copied_files': 0,
            'failed_files': 0,
            'categories': {cat: 0 for cat in self.CATEGORY_DIRS.keys()}
        }

    def process(self) -> Dict[str, Any]:
        """
        Process all documentation files.

        Returns:
            Statistics dictionary
        """
        if not self.input_dir.exists():
            raise FileNotFoundError(f"Input directory not found: {self.input_dir}")

        # Create output directory structure
        self._create_output_structure()

        print(f"Processing documentation from: {self.input_dir}")
        print(f"Output directory: {self.output_dir}\n")

        # Get system prompt
        system_prompt = self.llm_client.get_system_prompt()

        # Process files
        for item in self.input_dir.iterdir():
            if item.is_file() and item.suffix == '.md':
                self._process_markdown_file(item, system_prompt)
            elif item.is_dir() and item.name in self.COPY_AS_IS_DIRS:
                self._copy_directory(item)

        return self.stats

    def _create_output_structure(self):
        """Create output directory structure."""
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Create category directories
        for dir_name in self.CATEGORY_DIRS.values():
            (self.output_dir / dir_name).mkdir(exist_ok=True)

    def _process_markdown_file(self, file_path: Path, system_prompt: str):
        """
        Process a single markdown file with LLM.

        Args:
            file_path: Path to markdown file
            system_prompt: System prompt for LLM
        """
        self.stats['total_files'] += 1

        if self.verbose:
            print(f"Processing: {file_path.name}")
        else:
            print(f"Processing {file_path.name}...", end='', flush=True)

        try:
            # Read markdown content
            with open(file_path, 'r', encoding='utf-8') as f:
                markdown_content = f.read()

            # Process with LLM
            result = self.llm_client.process_documentation(
                markdown_content=markdown_content,
                source_filename=file_path.name,
                system_prompt=system_prompt
            )

            if result:
                # Determine output directory based on category
                category = result.get('category', 'other')
                output_dir = self.output_dir / self.CATEGORY_DIRS.get(category, 'other')

                # Create output filename (same stem, .json extension)
                output_file = output_dir / f"{file_path.stem}.json"

                # Write JSON output
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(result, f, indent=2, ensure_ascii=False)

                self.stats['processed_files'] += 1
                self.stats['categories'][category] = self.stats['categories'].get(category, 0) + 1

                if self.verbose:
                    print(f"  ✓ {file_path.name} → {category}/{output_file.name}")
                else:
                    print(f" ✓ [{category}]")

            else:
                self.stats['failed_files'] += 1
                if self.verbose:
                    print(f"  ✗ Failed to process {file_path.name}")
                else:
                    print(f" ✗")

        except Exception as e:
            self.stats['failed_files'] += 1
            if self.verbose:
                print(f"  ✗ Error processing {file_path.name}: {e}")
            else:
                print(f" ✗ Error: {e}")

    def _copy_directory(self, src_dir: Path):
        """
        Copy a directory as-is without processing.

        Args:
            src_dir: Source directory to copy
        """
        dest_dir = self.output_dir / src_dir.name

        if self.verbose:
            print(f"\nCopying directory: {src_dir.name}/")

        try:
            if dest_dir.exists():
                shutil.rmtree(dest_dir)

            shutil.copytree(src_dir, dest_dir)

            # Count files copied
            file_count = sum(1 for _ in dest_dir.rglob('*') if _.is_file())
            self.stats['copied_files'] += file_count

            if self.verbose:
                print(f"  ✓ Copied {file_count} files to {src_dir.name}/")
            else:
                print(f"Copied {src_dir.name}/ ({file_count} files)")

        except Exception as e:
            print(f"  ✗ Error copying {src_dir.name}: {e}")

    def print_summary(self):
        """Print processing summary."""
        print(f"\n{'='*60}")
        print(f"Documentation processing complete!")
        print(f"  Total files scanned: {self.stats['total_files']}")
        print(f"  Successfully processed: {self.stats['processed_files']}")
        print(f"  Files copied as-is: {self.stats['copied_files']}")
        print(f"  Failed: {self.stats['failed_files']}")
        print(f"\nCategory breakdown:")

        for category, count in sorted(self.stats['categories'].items()):
            if count > 0:
                dir_name = self.CATEGORY_DIRS[category]
                print(f"  {dir_name}: {count}")

        print(f"\nOutput location: {self.output_dir}")
        print(f"{'='*60}")


def process_documentation_command(args):
    """
    Execute the process-documentation subcommand.

    Args:
        args: Parsed command-line arguments
    """
    processor = DocumentationProcessor(
        input_dir=args.input,
        output_dir=args.output,
        llm_base_url=args.llm_url,
        verbose=args.verbose
    )

    try:
        processor.process()
        processor.print_summary()
    except KeyboardInterrupt:
        print("\n\nProcessing interrupted by user")
        processor.print_summary()
    except Exception as e:
        print(f"\nError during processing: {e}")
        import traceback
        traceback.print_exc()
