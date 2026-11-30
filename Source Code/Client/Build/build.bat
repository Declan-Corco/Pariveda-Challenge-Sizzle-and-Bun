@echo off
rem Builds the game into one file: Build\dist\Sizzle and Bun.exe (the Assets are inside it).
rem Needs PyInstaller: pip install pyinstaller
cd /d "%~dp0"
python -m PyInstaller --noconfirm --distpath dist --workpath work sizzle_and_bun.spec
if errorlevel 1 (
    echo The build failed, see the messages above
    pause
    exit /b 1
)
echo.
echo Done: Build\dist\Sizzle and Bun.exe
pause
