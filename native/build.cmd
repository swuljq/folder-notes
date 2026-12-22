@echo off
setlocal
cd /d "%~dp0"
if not exist build mkdir build
if not exist dist mkdir dist
if defined VCToolsInstallDir goto compile
for /f "usebackq tokens=*" %%v in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VS=%%v"
if not defined VS exit /b 1
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" || exit /b 1
:compile
set TEMP=%CD%\build
set TMP=%TEMP%
rc /nologo /fo build\app.res src\app.rc || exit /b 1
if /i "%~1"=="test" (
cl /nologo /utf-8 /std:c++17 /permissive- /W3 /O1 /GL /Gy /Gw /MT /EHsc /Fo:build\ /Fe:build\tests.exe src\tests.cpp build\app.res /link /LTCG /MANIFEST:EMBED /SUBSYSTEM:CONSOLE /OPT:REF /OPT:ICF /DYNAMICBASE /NXCOMPAT user32.lib gdi32.lib gdiplus.lib shell32.lib comdlg32.lib ole32.lib oleaut32.lib advapi32.lib comctl32.lib uuid.lib winsqlite3.lib msimg32.lib shlwapi.lib psapi.lib || exit /b 1
exit /b
)
cl /nologo /utf-8 /std:c++17 /permissive- /W3 /O1 /GL /Gy /Gw /MT /EHsc /Fo:build\ /Fe:dist\FolderNotes.exe src\main.cpp build\app.res /link /LTCG /MANIFEST:EMBED /SUBSYSTEM:WINDOWS /OPT:REF /OPT:ICF /DYNAMICBASE /NXCOMPAT user32.lib gdi32.lib gdiplus.lib shell32.lib comdlg32.lib ole32.lib oleaut32.lib advapi32.lib comctl32.lib uuid.lib winsqlite3.lib msimg32.lib shlwapi.lib psapi.lib || exit /b 1
if /i "%~1"=="exe" exit /b 0
powershell.exe -NoProfile -File package.ps1
exit /b %errorlevel%
