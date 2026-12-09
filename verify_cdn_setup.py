#!/usr/bin/env python3
"""
Verification script for CDN localization.
Checks that all files are in place and paths are correct.
"""

import os
from pathlib import Path

def check_file_exists(filepath, description):
    """Check if a file exists and report status."""
    exists = os.path.exists(filepath)
    status = "✓" if exists else "✗"
    size = os.path.getsize(filepath) if exists else 0
    size_kb = size / 1024 if size > 0 else 0
    print(f"{status} {description}")
    if exists:
        print(f"    Location: {filepath}")
        print(f"    Size: {size_kb:.1f} KB")
    return exists

def main():
    """Run verification checks."""
    print("=" * 70)
    print("CDN Localization Verification")
    print("=" * 70)
    print()
    
    base_path = Path(__file__).parent
    all_good = True
    
    files_to_check = {
        "Bootstrap CSS": "static/vendor/bootstrap/css/bootstrap.min.css",
        "Bootstrap JS": "static/vendor/bootstrap/js/bootstrap.bundle.min.js",
        "Bootstrap Icons CSS": "static/vendor/bootstrap-icons/bootstrap-icons.css",
        "Bootstrap Icons WOFF2": "static/vendor/bootstrap-icons/fonts/bootstrap-icons.woff2",
        "Bootstrap Icons WOFF": "static/vendor/bootstrap-icons/fonts/bootstrap-icons.woff",
        "jQuery": "static/vendor/jquery/jquery-3.7.1.min.js",
        "Select2 CSS": "static/vendor/select2/css/select2.min.css",
        "Select2 JS": "static/vendor/select2/js/select2.min.js",
        "Select2 Bootstrap Theme": "static/vendor/select2/css/select2-bootstrap-5-theme.min.css",
    }
    
    print("Checking downloaded files:\n")
    total_size = 0
    for description, filepath in files_to_check.items():
        full_path = base_path / filepath
        if check_file_exists(full_path, description):
            total_size += os.path.getsize(full_path)
        else:
            all_good = False
        print()
    
    print("=" * 70)
    print(f"Total size of local files: {total_size / 1024:.1f} KB")
    print("=" * 70)
    
    # Check template
    print("\nChecking base.html updates:\n")
    template_path = base_path / "templates/base.html"
    if os.path.exists(template_path):
        with open(template_path, 'r') as f:
            content = f.read()
            
        checks = {
            "Bootstrap CSS uses local path": "vendor/bootstrap/css/bootstrap.min.css" in content,
            "Bootstrap Icons CSS uses local path": "vendor/bootstrap-icons/bootstrap-icons.css" in content,
            "Select2 CSS uses local path": "vendor/select2/css/select2.min.css" in content,
            "Bootstrap JS uses local path": "vendor/bootstrap/js/bootstrap.bundle.min.js" in content,
            "jQuery uses local path": "vendor/jquery/jquery-3.7.1.min.js" in content,
            "Select2 JS uses local path": "vendor/select2/js/select2.min.js" in content,
            "No CDN references remain": "cdn.jsdelivr.net" not in content and "code.jquery.com" not in content,
        }
        
        for check_name, result in checks.items():
            status = "✓" if result else "✗"
            print(f"{status} {check_name}")
            if not result:
                all_good = False
    else:
        print("✗ templates/base.html not found")
        all_good = False
    
    print()
    print("=" * 70)
    if all_good:
        print("✓ ALL CHECKS PASSED!")
        print("✓ System is ready for offline use")
        print("\nNext steps:")
        print("1. Run: python manage.py runserver")
        print("2. Navigate to: http://localhost:8000/")
        print("3. Check browser console (F12) for any errors")
        print("4. Verify icons display correctly")
        print("5. Test Select2 dropdown filtering")
        print("6. Test dark/light theme toggle")
    else:
        print("✗ SOME CHECKS FAILED")
        print("Please review the output above for missing files or issues.")
    print("=" * 70)

if __name__ == '__main__':
    main()
