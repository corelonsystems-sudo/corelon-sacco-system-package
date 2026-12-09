# Corelon SACCO System - Local Installation

This package contains the Corelon SACCO System source code for local evaluation and development. It does **not** contain production passwords, email secrets, live member data, uploaded files, or the production database.

## Requirements

- Python 3.10 or newer
- Internet connection for installing Python packages
- About 500 MB free disk space

## Setup on Windows

1. Extract the ZIP file.
2. Open the extracted folder.
3. Double-click `setup_local.bat`.
4. When asked, create your local administrator username and password.
5. After setup completes, double-click `run_local.bat`.
6. Open `http://127.0.0.1:8000/` in your browser.

## Setup on Linux or macOS

1. Extract the ZIP file.
2. Open a terminal in the extracted folder.
3. Run:

```bash
chmod +x setup_local.sh run_local.sh
./setup_local.sh
```

4. When asked, create your local administrator username and password.
5. Start the system:

```bash
./run_local.sh
```

6. Open `http://127.0.0.1:8000/` in your browser.

## Local URLs

- Public landing page: `http://127.0.0.1:8000/`
- Staff login: `http://127.0.0.1:8000/accounts/login/`
- Member portal login: `http://127.0.0.1:8000/members/portal/login/`

## Notes

- The local copy starts with an empty SQLite database created during setup.
- Email sending requires SMTP settings and is not configured in this package.
- This package is for evaluation/development. Do not use it directly as a production installation.
