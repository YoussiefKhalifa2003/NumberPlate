#!/bin/bash
# One-click demo for a Mac (works on Linux too). Double-click "Start Demo.command", or run:  ./start_demo.sh
# The first run sets up Python 3.12 and the packages (a few minutes, needs internet). Later runs start in seconds.
set -e
cd "$(dirname "$0")"

# Downloaded as a ZIP? The Mac marks every file "from the internet" and unzipping can drop the run
# permission. Clear the mark and restore the permission, so double-clicking "Start Demo.command" works.
if [ "$(uname)" = "Darwin" ] && xattr -p com.apple.quarantine "Start Demo.command" >/dev/null 2>&1; then
  xattr -dr com.apple.quarantine . 2>/dev/null || true
fi
chmod +x start_demo.sh "Start Demo.command" run_demo.py 2>/dev/null || true

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if ! command -v uv >/dev/null 2>&1; then
  echo "› Installing uv (it sets up Python for the desk; one time)"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

if [ ! -x .venv/bin/python ] || ! .venv/bin/python -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null; then
  echo "› Setting up Python 3.12 (one time)"
  rm -rf .venv
  uv venv --python 3.12 .venv
fi

# install the packages, and again whenever requirements-lock.txt changes (after a git pull)
if [ ! -f .venv/.lock-stamp ] || ! cmp -s requirements-lock.txt .venv/.lock-stamp; then
  echo "› Installing packages (one time, a few minutes)"
  uv pip install --python .venv/bin/python -r requirements-lock.txt
  cp requirements-lock.txt .venv/.lock-stamp
fi

exec .venv/bin/python run_demo.py "$@"
