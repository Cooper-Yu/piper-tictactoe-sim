# SPDX-License-Identifier: AGPL-3.0-only
"""Create the corresponding-source bundle embedded by application/Dockerfile."""
from pathlib import Path
import tarfile

root = Path(__file__).resolve().parents[1]
target = root / 'application/source.tar.gz'
excluded = {'.git', '.env', '.venv', '__pycache__', 'models', 'build', 'install',
            'log', 'runtime_logs', 'verification', 'generated'}
with tarfile.open(target, 'w:gz') as archive:
    for p in sorted(root.rglob('*')):
        rel = p.relative_to(root)
        if any(part in excluded for part in rel.parts) or p == target:
            continue
        if p.is_file() and not p.is_symlink() and p.suffix not in {'.pyc', '.pt'}:
            archive.add(p, arcname=str(rel), recursive=False)
print(target)
