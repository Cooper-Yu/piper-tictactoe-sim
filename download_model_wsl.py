# SPDX-License-Identifier: AGPL-3.0-only
"""Download the public checkpoint through Windows networking from Ubuntu WSL."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

REVISION = '94f75f13e5c83150b5226957ea5854c24ca1ff2e'
URL = ('https://huggingface.co/Cooper1112/yolo26n-xo-detection/resolve/'
       + REVISION + '/xo_newest.pt')
SHA256 = '1efa1bca908cb9efb8c2d1d10bf8676eb8026f44ed21fbfe7bcf179fab25b036'


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', default='models')
    args = parser.parse_args()
    kernel = Path('/proc/sys/kernel/osrelease')
    if not kernel.is_file() or 'microsoft' not in kernel.read_text().lower():
        parser.error('Run this helper from Ubuntu WSL with Windows interop enabled')
    if not shutil.which('powershell.exe') or not shutil.which('wslpath'):
        parser.error('Windows PowerShell and wslpath must be available through WSL interop')
    directory = Path(args.directory).expanduser().resolve()
    created = not directory.exists()
    directory.mkdir(parents=True, exist_ok=True)
    if created:
        directory.chmod(0o755)
    destination = directory/'xo_newest.pt'
    if destination.is_symlink():
        raise RuntimeError('Refusing to replace a symbolic-link model path')
    if destination.exists():
        if checksum(destination) != SHA256:
            raise RuntimeError('An existing model has a different checksum; it was left unchanged')
        print(json.dumps({'model': str(destination), 'sha256': SHA256, 'downloaded': False}))
        return
    fd, name = tempfile.mkstemp(prefix='.xo-download-', suffix='.part', dir=directory)
    os.close(fd)
    temporary = Path(name)
    try:
        win_path = subprocess.check_output(['wslpath', '-w', str(temporary)], text=True).strip()
        # PowerShell single-quoted literals escape apostrophes by doubling them.
        quoted_path = "'" + win_path.replace("'", "''") + "'"
        script = ("$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
                  "Invoke-WebRequest -UseBasicParsing -Uri '"+URL+"' -OutFile "
                  + quoted_path + ' -TimeoutSec 60')
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive',
                                 '-Command', script], capture_output=True, timeout=90)
        if result.returncode:
            raise RuntimeError('Windows model download failed: '
                               + result.stderr.decode('utf-8', errors='replace')[-1200:])
        actual = checksum(temporary)
        if actual != SHA256:
            raise RuntimeError('Downloaded model checksum mismatch; the partial file was discarded')
        temporary.chmod(0o644)
        temporary.replace(destination)
        print(json.dumps({'model': str(destination), 'sha256': actual, 'downloaded': True,
                          'network': 'Windows PowerShell', 'revision': REVISION}))
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
