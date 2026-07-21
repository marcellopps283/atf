import json
import zipfile
import os
import tempfile
import shutil
from pathlib import Path
from typing import Optional, List, Dict
from datetime import datetime, timezone

from .models import ThreadBundle, ThreadMetadata, Event
from .utils import logger

class ATFBundleManager:
    # A simple in-memory cache of snapshot contents: { (bundle_path, snapshot_name): bytes }
    _snapshot_cache: Dict[tuple, bytes] = {}

    @staticmethod
    def save(bundle: ThreadBundle, output_path: str, workspace_root: Optional[str] = None):
        """
        Saves a ThreadBundle into a zipped .atf file.
        If workspace_root is provided, it attempts to snapshot files listed in workspace.snapshots
        from their actual locations and pack them.
        Preserves any pre-existing snapshot files in an existing bundle file if not explicitly overwritten.
        """
        # Ensure parent directories exist
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Read existing snapshots from old zip if it exists to prevent data loss
        existing_snapshots: Dict[str, bytes] = {}
        if os.path.exists(output_path):
            try:
                with zipfile.ZipFile(output_path, 'r') as old_zip:
                    for zip_file_name in old_zip.namelist():
                        if zip_file_name.startswith("snapshots/") and zip_file_name != "snapshots/":
                            existing_snapshots[zip_file_name] = old_zip.read(zip_file_name)
            except Exception as e:
                logger.warning(f"Could not inspect existing bundle for snapshot preservation: {e}")

        # Create temp file first to be crash-safe
        temp_dir = tempfile.mkdtemp()
        temp_zip_path = Path(temp_dir) / "temp.atf"
        
        try:
            new_packed_zip_paths = set()
            with zipfile.ZipFile(temp_zip_path, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                # Write metadata.json (pretty printed)
                metadata_json = bundle.metadata.model_dump_json(indent=2)
                zip_file.writestr('metadata.json', metadata_json)
                
                # Write thread.jsonl (line by line JSON serialization)
                thread_lines = []
                for event in bundle.events:
                    thread_lines.append(event.model_dump_json())
                zip_file.writestr('thread.jsonl', '\n'.join(thread_lines) + '\n')
                
                # Pack snapshots if workspace_root is provided
                if workspace_root:
                    root_path = Path(workspace_root)
                    for relative_file, zip_snapshot_path in bundle.metadata.workspace.snapshots.items():
                        actual_file_path = root_path / relative_file
                        full_zip_path = f"snapshots/{zip_snapshot_path}"
                        if actual_file_path.exists() and actual_file_path.is_file():
                            with open(actual_file_path, 'rb') as f:
                                zip_file.writestr(full_zip_path, f.read())
                                new_packed_zip_paths.add(full_zip_path)
                        else:
                            logger.warning(
                                f"Declared snapshot file not found in workspace: {relative_file} "
                                f"(expected at {actual_file_path}). Skipping snapshot packaging."
                            )

                # Preserve existing snapshots that were not re-packed from workspace
                for zip_path, content_bytes in existing_snapshots.items():
                    if zip_path not in new_packed_zip_paths:
                        zip_file.writestr(zip_path, content_bytes)

            # Clear cache for this output path since content changed
            keys_to_clear = [k for k in ATFBundleManager._snapshot_cache.keys() if k[0] == output_path]
            for k in keys_to_clear:
                del ATFBundleManager._snapshot_cache[k]

            # Atomically replace destination file
            if os.path.exists(output_path):
                os.remove(output_path)
            shutil.move(str(temp_zip_path), output_path)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @staticmethod
    def load(bundle_path: str) -> ThreadBundle:
        """
        Loads a ThreadBundle from a zipped .atf file.
        """
        if not os.path.exists(bundle_path):
            raise FileNotFoundError(f"ATF bundle not found: {bundle_path}")
            
        with zipfile.ZipFile(bundle_path, 'r') as zip_file:
            # Read metadata.json
            metadata_data = zip_file.read('metadata.json').decode('utf-8')
            metadata = ThreadMetadata.model_validate_json(metadata_data)
            
            # Read thread.jsonl
            thread_data = zip_file.read('thread.jsonl').decode('utf-8')
            events = []
            for line in thread_data.splitlines():
                line = line.strip()
                if line:
                    events.append(Event.model_validate_json(line))
            
            return ThreadBundle(metadata=metadata, events=events)

    @classmethod
    def get_snapshot_content(cls, bundle_path: str, snapshot_name: str) -> bytes:
        """
        Retrieves the raw bytes of a file snapshot within the ATF bundle (cached).
        """
        cache_key = (bundle_path, snapshot_name)
        if cache_key in cls._snapshot_cache:
            return cls._snapshot_cache[cache_key]

        with zipfile.ZipFile(bundle_path, 'r') as zip_file:
            zip_path = f"snapshots/{snapshot_name}"
            if zip_path in zip_file.namelist():
                content = zip_file.read(zip_path)
                cls._snapshot_cache[cache_key] = content
                return content
            raise FileNotFoundError(f"Snapshot {snapshot_name} not found in bundle {bundle_path}")

    @staticmethod
    def list_snapshots(bundle_path: str) -> List[str]:
        """
        Lists relative paths of all snapshots stored in the bundle.
        """
        with zipfile.ZipFile(bundle_path, 'r') as zip_file:
            snapshots = []
            for name in zip_file.namelist():
                if name.startswith("snapshots/") and name != "snapshots/":
                    # Strip "snapshots/" prefix
                    snapshots.append(name[len("snapshots/"):])
            return snapshots

    @classmethod
    def extract_all_snapshots(cls, bundle_path: str, target_directory: str):
        """
        Extracts all snapshots in the bundle to the target directory.
        Defends against Zip Path Traversal security vulnerabilities.
        """
        target_dir_path = Path(target_directory).resolve()
        target_dir_path.mkdir(parents=True, exist_ok=True)
        
        with zipfile.ZipFile(bundle_path, 'r') as zip_file:
            for file_info in zip_file.infolist():
                if file_info.filename.startswith("snapshots/") and not file_info.is_dir():
                    # Get relative path without the 'snapshots/' prefix
                    rel_path = file_info.filename[len("snapshots/"):]
                    
                    # Sanitize target path to prevent path traversal
                    dest_file = (target_dir_path / rel_path).resolve()
                    if not dest_file.is_relative_to(target_dir_path):
                        raise PermissionError(
                            f"Path traversal vulnerability detected in zip file snapshot: {file_info.filename}"
                        )
                    
                    content = zip_file.read(file_info.filename)
                    dest_file.parent.mkdir(parents=True, exist_ok=True)
                    with open(dest_file, 'wb') as f:
                        f.write(content)

    @classmethod
    def append_event(cls, bundle_path: str, event: Event):
        """
        Appends an event to an existing ATF bundle thread and updates the metadata updated_at timestamp.
        """
        bundle = cls.load(bundle_path)
        bundle.events.append(event)
        bundle.metadata.updated_at = datetime.now(timezone.utc)
        
        # Save bundle back, preserving any existing packaged snapshots
        cls.save(bundle, bundle_path)
