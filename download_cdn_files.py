#!/usr/bin/env python3
"""
Script to download all CDN files locally for offline use.
Run this script to download all required CDN dependencies.
"""

import os
import urllib.request
import urllib.error
from pathlib import Path

# Define CDN downloads
CDN_FILES = {
    # Bootstrap CSS
    'static/vendor/bootstrap/css/bootstrap.min.css': 
        'https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css',
    
    # Bootstrap JavaScript
    'static/vendor/bootstrap/js/bootstrap.bundle.min.js': 
        'https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js',
    
    # Bootstrap Icons CSS
    'static/vendor/bootstrap-icons/bootstrap-icons.css': 
        'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/bootstrap-icons.css',
    
    # Bootstrap Icons fonts
    'static/vendor/bootstrap-icons/fonts/bootstrap-icons.woff': 
        'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/fonts/bootstrap-icons.woff',
    'static/vendor/bootstrap-icons/fonts/bootstrap-icons.woff2': 
        'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/fonts/bootstrap-icons.woff2',
    
    # jQuery
    'static/vendor/jquery/jquery-3.7.1.min.js': 
        'https://code.jquery.com/jquery-3.7.1.min.js',
    
    # Select2 CSS
    'static/vendor/select2/css/select2.min.css': 
        'https://cdn.jsdelivr.net/npm/select2@4.1.0-rc.0/dist/css/select2.min.css',
    
    # Select2 JavaScript
    'static/vendor/select2/js/select2.min.js': 
        'https://cdn.jsdelivr.net/npm/select2@4.1.0-rc.0/dist/js/select2.min.js',
    
    # Select2 Bootstrap 5 Theme
    'static/vendor/select2/css/select2-bootstrap-5-theme.min.css': 
        'https://cdn.jsdelivr.net/npm/select2-bootstrap-5-theme@1.3.0/dist/select2-bootstrap-5-theme.min.css',
}

def download_file(url, filepath):
    """Download a file from URL and save locally."""
    try:
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        print(f"Downloading: {url}")
        print(f"Saving to: {filepath}")
        
        urllib.request.urlretrieve(url, filepath)
        print(f"✓ Successfully downloaded: {filepath}\n")
        return True
    except urllib.error.URLError as e:
        print(f"✗ Error downloading {url}: {e}\n")
        return False
    except Exception as e:
        print(f"✗ Unexpected error downloading {url}: {e}\n")
        return False

def main():
    """Download all CDN files."""
    print("=" * 70)
    print("CDN File Downloader - PhysioNutritionClinic")
    print("=" * 70)
    print(f"\nTotal files to download: {len(CDN_FILES)}\n")
    
    success_count = 0
    failed_count = 0
    
    for filepath, url in CDN_FILES.items():
        if download_file(url, filepath):
            success_count += 1
        else:
            failed_count += 1
    
    print("=" * 70)
    print(f"Download Summary:")
    print(f"  ✓ Successful: {success_count}")
    print(f"  ✗ Failed: {failed_count}")
    print("=" * 70)
    
    if failed_count == 0:
        print("\n✓ All files downloaded successfully!")
        print("✓ You can now use the local files in your templates.")
    else:
        print(f"\n✗ {failed_count} file(s) failed to download.")
        print("Please check your internet connection and try again.")

if __name__ == '__main__':
    main()
