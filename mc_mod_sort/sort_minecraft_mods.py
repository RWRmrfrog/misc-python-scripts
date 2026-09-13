#!/usr/bin/env python3
"""
Minecraft Mod Sorter
Sorts mod JAR files into server-required and client-only folders based on mod metadata.
"""

import os
import shutil
import zipfile
import json
from pathlib import Path


# Common client-only mods (keywords to check in mod names/IDs)
CLIENT_ONLY_KEYWORDS = [
    'betterf3', 'configured', 'mod-menu', 
    'fancymenu', 'appleskin', 'keymap', 'BridgingMod',
    'yeetusexperimentus', 'e4mc', 'titlebarchanger','sss',
    'voxy', 'sound-physics-remastered', 'satisfying_buttons', 'RPRenames',
    'onsoulfire', 'no-resource-pack-warnings', 'NoChatRestrictions', 'entity-culling', 
    'entity_culling', 'entityculling', 'draggable_lists', 'coolrain', 
    'BetterAdvancements', 'SubtleEffects-fabric', 'mcef'
]

# Mods that should ALWAYS be server-side (takes precedence over client-only detection)
SERVER_REQUIRED_KEYWORDS = [
    'watermedia', 'watervision', 'structurize', 'flywheel'
]


def read_fabric_mod_json(jar_path):
    """Extract and parse fabric.mod.json from a JAR file."""
    try:
        with zipfile.ZipFile(jar_path, 'r') as jar:
            if 'fabric.mod.json' in jar.namelist():
                with jar.open('fabric.mod.json') as f:
                    return json.load(f)
    except Exception as e:
        print(f"  Warning: Could not read fabric.mod.json from {jar_path.name}: {e}")
    return None


def read_forge_mods_toml(jar_path):
    """Extract and parse META-INF/mods.toml from a JAR file."""
    try:
        with zipfile.ZipFile(jar_path, 'r') as jar:
            toml_paths = ['META-INF/mods.toml', 'META-INF/MODS.TOML']
            for toml_path in toml_paths:
                if toml_path in jar.namelist():
                    with jar.open(toml_path) as f:
                        content = f.read().decode('utf-8')
                        return content
    except Exception as e:
        print(f"  Warning: Could not read mods.toml from {jar_path.name}: {e}")
    return None


def is_client_only_mod(jar_path):
    """
    Determine if a mod is client-only by checking:
    1. Server-required keyword override (takes precedence)
    2. Fabric mod metadata (environment field)
    3. Forge mod metadata (side field)
    4. Common client-only mod keywords
    """
    filename = jar_path.name.lower()
    
    # First check if this is a server-required mod (takes precedence over everything)
    if any(keyword in filename for keyword in SERVER_REQUIRED_KEYWORDS):
        return False
    
    # Check Fabric metadata
    fabric_meta = read_fabric_mod_json(jar_path)
    if fabric_meta:
        # Check environment field
        environment = fabric_meta.get('environment', 'universal')
        if environment == 'client':
            return True
        
        # Check mod ID against server-required keywords first
        mod_id = fabric_meta.get('id', '').lower()
        if any(keyword in mod_id for keyword in SERVER_REQUIRED_KEYWORDS):
            return False
        
        # Check mod ID against known client-only keywords
        if any(keyword in mod_id for keyword in CLIENT_ONLY_KEYWORDS):
            return True
    
    # Check Forge metadata
    forge_meta = read_forge_mods_toml(jar_path)
    if forge_meta:
        # Look for side="CLIENT" in the TOML
        if 'side="CLIENT"' in forge_meta or "side='CLIENT'" in forge_meta:
            return True
    
    # Check filename against known client-only keywords
    if any(keyword in filename for keyword in CLIENT_ONLY_KEYWORDS):
        return True
    
    return False


def sort_mods(source_dir, server_dir, client_dir):
    """
    Sort mod JAR files from source_dir into server_dir and client_dir.
    
    Args:
        source_dir: Directory containing the mod JAR files
        server_dir: Destination for server-required mods
        client_dir: Destination for client-only/optional mods
    """
    source_path = Path(source_dir)
    server_path = Path(server_dir)
    client_path = Path(client_dir)
    
    # Create output directories
    server_path.mkdir(parents=True, exist_ok=True)
    client_path.mkdir(parents=True, exist_ok=True)
    
    # Find all JAR files
    jar_files = list(source_path.glob('*.jar'))
    
    if not jar_files:
        print(f"No JAR files found in {source_dir}")
        return
    
    print(f"Found {len(jar_files)} JAR files to sort...\n")
    
    client_count = 0
    server_count = 0
    
    for jar_file in jar_files:
        print(f"Processing: {jar_file.name}")
        
        if is_client_only_mod(jar_file):
            dest = client_path / jar_file.name
            shutil.copy2(jar_file, dest)
            print(f"  -> Client-only/Optional")
            client_count += 1
        else:
            dest = server_path / jar_file.name
            shutil.copy2(jar_file, dest)
            print(f"  -> Server-required")
            server_count += 1
    
    print(f"\n{'='*60}")
    print(f"Sorting complete!")
    print(f"  Server-required mods: {server_count}")
    print(f"  Client-only/Optional mods: {client_count}")
    print(f"{'='*60}")


def main():
    """Main entry point for the script."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Sort Minecraft mod JAR files into server and client folders.'
    )
    parser.add_argument(
        'source',
        help='Source directory containing mod JAR files'
    )
    parser.add_argument(
        '--server-dir',
        default='server_mods',
        help='Output directory for server-required mods (default: server_mods)'
    )
    parser.add_argument(
        '--client-dir',
        default='client_mods',
        help='Output directory for client-only/optional mods (default: client_mods)'
    )
    
    args = parser.parse_args()
    
    if not os.path.exists(args.source):
        print(f"Error: Source directory '{args.source}' does not exist")
        return 1
    
    sort_mods(args.source, args.server_dir, args.client_dir)
    return 0


if __name__ == '__main__':
    exit(main())
