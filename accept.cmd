@echo off
rem Every automated check there is. See tools\accept.py.
cd /d "%~dp0" && uv run python -m tools.accept %*
