from pathlib import Path
import shutil
for name in ('/opt/piper-platform','/root','/tmp','/var/tmp','/var/cache/apt/archives','/var/lib/apt/lists'):
    p=Path(name)
    if p.exists(): shutil.rmtree(p)
    p.mkdir(parents=True,exist_ok=True)
for p in Path('/home/sim').iterdir():
    if p.name != '.local':
        if p.is_dir() and not p.is_symlink(): shutil.rmtree(p)
        else: p.unlink()
for p in Path('/home/sim/.local').rglob('*.pth'):
    if '/opt/piper-platform' in p.read_text(errors='ignore'): p.unlink()
Path('/opt/piper-platform/runtime_logs').mkdir(parents=True)
