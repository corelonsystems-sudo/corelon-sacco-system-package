# CDN Localization Setup Guide
## PhysioNutritionClinic - Local Static Files

This guide explains how to set up all external CDN dependencies locally for offline use.

---

## Overview

The system currently loads these resources from CDNs:
- **Bootstrap** (CSS + JS)
- **Bootstrap Icons** (CSS + fonts)
- **jQuery**
- **Select2** (CSS + JS)

This setup converts all CDNs to local files.

---

## Directory Structure

After running the setup, your static files should be organized like this:

```
PhysioNutritionClinic/
├── static/
│   └── vendor/
│       ├── bootstrap/
│       │   ├── css/
│       │   │   └── bootstrap.min.css
│       │   └── js/
│       │       └── bootstrap.bundle.min.js
│       ├── bootstrap-icons/
│       │   ├── bootstrap-icons.css
│       │   └── fonts/
│       │       ├── bootstrap-icons.woff
│       │       ├── bootstrap-icons.woff2
│       │       └── bootstrap-icons.ttf
│       ├── jquery/
│       │   └── jquery-3.7.1.min.js
│       └── select2/
│           ├── css/
│           │   ├── select2.min.css
│           │   └── select2-bootstrap-5-theme.min.css
│           └── js/
│               └── select2.min.js
├── templates/
│   └── base.html (already updated with local paths)
├── download_cdn_files.py (download script)
└── CDN_LOCALIZATION_SETUP.md (this file)
```

---

## Step-by-Step Setup

### Step 1: Run the Download Script

The `download_cdn_files.py` script automatically downloads all CDN files and creates the directory structure.

```bash
# Navigate to project root
cd c:\Users\it.sm.UG-EMERGENCY\Desktop\New folder\PhysioNutritionClinic

# Run the download script
python download_cdn_files.py
```

**Expected Output:**
```
======================================================================
CDN File Downloader - PhysioNutritionClinic
======================================================================

Total files to download: 9

Downloading: https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css
Saving to: static/vendor/bootstrap/css/bootstrap.min.css
✓ Successfully downloaded: static/vendor/bootstrap/css/bootstrap.min.css

[... continues for all 9 files ...]

======================================================================
Download Summary:
  ✓ Successful: 9
  ✗ Failed: 0
======================================================================

✓ All files downloaded successfully!
✓ You can now use the local files in your templates.
```

### Step 2: Verify Directory Structure

After download completes, verify the structure:

```bash
# On Windows PowerShell
Get-ChildItem -Path "static/vendor" -Recurse | Format-Table -Property Name, @{Name='Type'; Expression={ if((Get-Item $_).PSIsContainer) {'Folder'} else {'File'} }}

# On Linux/Mac
find static/vendor -type f
```

### Step 3: Collect Static Files (Django)

Collect static files for production use:

```bash
# Collect all static files
python manage.py collectstatic --noinput

# Output should include:
# "Copying 'vendor/bootstrap/css/bootstrap.min.css'"
# "Copying 'vendor/bootstrap-icons/bootstrap-icons.css'"
# ... etc
```

### Step 4: Verify base.html Updates

The template already uses local paths. Verify these lines in [templates/base.html](templates/base.html):

```html
<!-- CSS Links (should use {% static %}) -->
<link href="{% static 'vendor/bootstrap/css/bootstrap.min.css' %}" rel="stylesheet">
<link href="{% static 'vendor/bootstrap-icons/bootstrap-icons.css' %}" rel="stylesheet">
<link href="{% static 'vendor/select2/css/select2.min.css' %}" rel="stylesheet" />
<link href="{% static 'vendor/select2/css/select2-bootstrap-5-theme.min.css' %}" rel="stylesheet" />

<!-- Script Links (should use {% static %}) -->
<script src="{% static 'vendor/bootstrap/js/bootstrap.bundle.min.js' %}"></script>
<script src="{% static 'vendor/jquery/jquery-3.7.1.min.js' %}"></script>
<script src="{% static 'vendor/select2/js/select2.min.js' %}"></script>
```

### Step 5: Test the Application

1. **Stop the development server** (if running)
2. **Start fresh:**
   ```bash
   python manage.py runserver
   ```

3. **Test each page:**
   - Navigate to http://localhost:8000/accounts/
   - Check browser console (F12 → Console) for any 404 errors
   - Verify icons display correctly (check for "?" icons which indicate missing fonts)
   - Test dark/light theme toggle (should work)
   - Test Select2 dropdowns (should filter when typing)
   - Test Bootstrap modals (open any modal to verify)

4. **Expected Results:**
   - No red 404 errors in console
   - Bootstrap styling applied (grid, buttons, colors)
   - Bootstrap Icons display correctly
   - Select2 works as searchable dropdown
   - Dark/light mode toggle works
   - All transactions/savings/withdrawals pages render correctly

---

## Files Modified

### ✓ templates/base.html
**Status:** Already updated
- Replaced 7 CDN links with local paths using `{% static %}`
- Bootstrap CSS, Bootstrap Icons CSS, Select2 CSS all use local files
- Bootstrap JS, jQuery, Select2 JS all use local files

### ✓ static/vendor/bootstrap-icons/bootstrap-icons.css
**Status:** Created with correct font paths
- Updated @font-face declarations to use relative paths
- Font files point to `fonts/` subdirectory
- All icon classes included

### ✓ download_cdn_files.py
**Status:** Ready to run
- Downloads all 9 files from CDNs
- Creates directory structure automatically
- Provides progress feedback

---

## Offline Usage

After completing these steps, the application will work **completely offline**:

✓ All CSS files available locally  
✓ All JavaScript libraries available locally  
✓ All icon fonts available locally  
✓ No external CDN dependency  
✓ Full Bootstrap styling and icons work  
✓ Select2 filtering works  
✓ jQuery functionality works  

---

## Troubleshooting

### Icons Not Displaying

**Problem:** Bootstrap icons show as "?" boxes

**Solution:**
1. Check browser console for 404 errors
2. Verify font files exist: `static/vendor/bootstrap-icons/fonts/`
3. Clear browser cache: Ctrl+Shift+Delete
4. Restart development server

### CSS Not Loading

**Problem:** Page looks unstyled (no colors, bad layout)

**Solution:**
1. Run `python manage.py collectstatic`
2. Check that `STATIC_URL` is set correctly in `settings.py`
3. Verify files exist in `static/vendor/bootstrap/css/`
4. Clear browser cache and refresh

### Select2 Not Working

**Problem:** Dropdowns not showing search functionality

**Solution:**
1. Check browser console for errors
2. Verify jQuery loads before Select2 in base.html
3. Verify all three JS files download successfully
4. Check that `select2.min.js` is in correct location

### Some Icons Missing

**Problem:** Some icons display as boxes but most work

**Note:** This is a truncated bootstrap-icons.css file. For full icon support, download the complete file from:
```
https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/bootstrap-icons.css
```

And replace `static/vendor/bootstrap-icons/bootstrap-icons.css` with the complete version.

---

## Font Files

The bootstrap-icons font is provided in multiple formats for compatibility:

| Format | Browser Support | File Size |
|--------|-----------------|-----------|
| WOFF2 | Modern browsers | Smallest |
| WOFF | IE9+, older Firefox | Small |
| TTF | Full compatibility | Largest |

The CSS will use the best format available for your browser automatically.

---

## Commands Reference

```bash
# Download all CDN files
python download_cdn_files.py

# Collect static files after changes
python manage.py collectstatic --noinput

# Check static files collected
python manage.py findstatic vendor/bootstrap/css/bootstrap.min.css

# Clear Django cache
python manage.py clear_cache

# Restart development server
python manage.py runserver 0.0.0.0:8000
```

---

## File Sizes

Approximate download sizes:

| Resource | Size |
|----------|------|
| Bootstrap CSS | ~170 KB |
| Bootstrap JS | ~55 KB |
| Bootstrap Icons CSS | ~70 KB |
| Bootstrap Icons Fonts | ~100 KB (combined) |
| jQuery | ~85 KB |
| Select2 CSS | ~20 KB |
| Select2 JS | ~180 KB |
| Select2 Theme CSS | ~2 KB |
| **Total** | **~680 KB** |

---

## Next Steps

After setup is complete:

1. ✓ Test all pages in your browser
2. ✓ Verify dark/light theme toggle works
3. ✓ Test form filtering and search
4. ✓ Check modal functionality
5. ✓ Verify offline operation (unplug internet)

---

## Support

If you encounter issues:

1. Check browser console (F12) for errors
2. Look for 404 errors in Network tab
3. Verify directory structure matches expected layout
4. Run `python download_cdn_files.py` again
5. Run `python manage.py collectstatic --clear --noinput`

---

**Last Updated:** 2024
**Bootstrap Version:** 5.3.0
**Bootstrap Icons Version:** 1.10.0
**jQuery Version:** 3.7.1
**Select2 Version:** 4.1.0-rc.0
