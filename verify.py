"""Run quality gates without Bash. Install backend and frontend dependencies first."""
import shutil
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent

def main():
    npm = shutil.which('npm.cmd') or shutil.which('npm') or 'npm'
    commands = [(ROOT/'backend', [sys.executable, '-m', 'ruff', 'check', '.']), (ROOT/'backend', [sys.executable, '-m', 'pytest', '-q']), *[(ROOT/'frontend', [npm, *cmd]) for cmd in [('audit','--omit=dev','--audit-level=high'),('exec','--','tsc','--noEmit'),('run','lint'),('test',),('run','build'),('run','e2e','--','--workers=1')]]]
    failed = []
    for cwd, cmd in commands:
        print('\n>>>', ' '.join(cmd), flush=True)
        try:
            if subprocess.run(cmd, cwd=cwd).returncode: failed.append(' '.join(cmd))
        except OSError as e: failed.append(str(e))
    print('Failed:', failed or 'none'); return int(bool(failed))
if __name__ == '__main__':
    raise SystemExit(main())
