@echo off
cd /d "%~dp0"
if defined FOLDER_NOTES_PYTHONW (
    start "" "%FOLDER_NOTES_PYTHONW%" "%~dp0main.py" %*
) else (
    start "" pythonw "%~dp0main.py" %*
)
