#!/usr/bin/env python3
"""Prepare a local development copy of Corelon SACCO System."""
import os
import secrets
import string
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / '.venv'
ENV_FILE = ROOT / '.env'


def pyexe():
    if os.name == 'nt':
        return VENV / 'Scripts' / 'python.exe'
    return VENV / 'bin' / 'python'


def run(command):
    print('+', ' '.join(str(c) for c in command))
    subprocess.check_call([str(c) for c in command], cwd=ROOT)


def create_env_file():
    if ENV_FILE.exists():
        return
    alphabet = string.ascii_letters + string.digits + '-_'
    secret = ''.join(secrets.choice(alphabet) for _ in range(64))
    ENV_FILE.write_text(
        'SECRET_KEY=' + secret + '\n'
        'DEBUG=True\n'
        'ALLOWED_HOSTS=127.0.0.1,localhost\n'
        'CSRF_TRUSTED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000\n'
        'SITE_URL=http://127.0.0.1:8000\n',
        encoding='utf-8',
    )
    print('Created local .env')


def main():
    if sys.version_info < (3, 10):
        raise SystemExit('Python 3.10 or newer is required.')

    if not pyexe().exists():
        print('Creating virtual environment...')
        run([sys.executable, '-m', 'venv', VENV])

    create_env_file()
    py = pyexe()
    run([py, '-m', 'pip', 'install', '--upgrade', 'pip'])
    run([py, '-m', 'pip', 'install', '-r', 'requirements.txt'])
    run([py, 'manage.py', 'migrate'])

    answer = input('Create a local administrator account now? [Y/n] ').strip().lower()
    if answer not in ('n', 'no'):
        run([py, 'manage.py', 'createsuperuser'])

    print('\nSetup complete.')
    if os.name == 'nt':
        print('Start the system with: run_local.bat')
    else:
        print('Start the system with: ./run_local.sh')
    print('Then open: http://127.0.0.1:8000/')


if __name__ == '__main__':
    main()
