@echo off
cd /d "%~dp0"
if defined FOLDER_NOTES_PYTHON (
    "%FOLDER_NOTES_PYTHON%" "%~dp0main.py" --debug %*
) else (
    python "%~dp0main.py" --debug %*
)
pause
