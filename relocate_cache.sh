#!/usr/bin/env bash
# relocate_cache.sh
# Moves the Antigravity local cache to the external drive to free up SSD space.

set -euo pipefail

# Define source and destination
ORIGINAL_CACHE="$HOME/.gemini"
EXTERNAL_CACHE="/Volumes/Caitlin/Downloads/antigravity-cache"

echo "=========================================="
echo " Antigravity Cache Relocation Script"
echo "=========================================="

# Check if external drive is available
if [ ! -d "/Volumes/Caitlin/Downloads" ]; then
    echo "❌ Error: External drive /Volumes/Caitlin/Downloads not found!"
    exit 1
fi

# Create target directory if it doesn't exist
if [ ! -d "$EXTERNAL_CACHE" ]; then
    echo "Creating cache directory on external drive..."
    mkdir -p "$EXTERNAL_CACHE"
fi

# If a symlink already exists at the source, we might already be done
if [ -L "$ORIGINAL_CACHE" ]; then
    CURRENT_TARGET=$(readlink "$ORIGINAL_CACHE")
    if [ "$CURRENT_TARGET" = "$EXTERNAL_CACHE" ]; then
        echo "✅ Cache is already correctly symlinked to $EXTERNAL_CACHE."
        exit 0
    else
        echo "⚠️ $ORIGINAL_CACHE is a symlink pointing to $CURRENT_TARGET."
        echo "Please remove it manually before running this script."
        exit 1
    fi
fi

# If the original cache is a real folder, we need to move it
if [ -d "$ORIGINAL_CACHE" ]; then
    echo "Migrating existing cache data to external drive (this might take a moment)..."
    # Copy contents over
    cp -R "$ORIGINAL_CACHE/"* "$EXTERNAL_CACHE/" 2>/dev/null || true
    
    echo "Backing up original cache to ${ORIGINAL_CACHE}.backup"
    mv "$ORIGINAL_CACHE" "${ORIGINAL_CACHE}.backup"
fi

# Create the symlink
echo "Creating symlink from $ORIGINAL_CACHE -> $EXTERNAL_CACHE"
ln -s "$EXTERNAL_CACHE" "$ORIGINAL_CACHE"

echo "✅ Success! The Antigravity cache is now writing to your external drive."
echo "Note: You can safely delete ${ORIGINAL_CACHE}.backup after verifying everything works."
