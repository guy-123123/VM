@echo off
setlocal

REM Jump to the project root (parent of the folder containing this .bat)
pushd "%~dp0.."

set SRC=%~1
set DST=%~2

if "%SRC%"=="" set SRC=boot.asm
if "%DST%"=="" set DST=boot.elf

if /I "%SRC%"=="run" (
    call :build boot.asm boot.elf
    if errorlevel 1 ( popd & exit /b 1 )
    echo.
    echo === Running main.py ===
    python main.py
    popd
    exit /b %errorlevel%
)

if /I "%SRC%"=="clean" (
    if exist boot.elf del boot.elf
    echo cleaned boot.elf
    popd
    exit /b 0
)

call :build "%SRC%" "%DST%"
set RC=%errorlevel%
popd
exit /b %RC%

:build
setlocal
set IN=%~1
set OUT=%~2
if not exist "%IN%" (
    echo [build] error: source file "%IN%" not found
    endlocal
    exit /b 1
)
echo [build] assembling %IN% -^> %OUT%
python -m tools.build "%IN%" "%OUT%"
if errorlevel 1 (
    echo [build] FAILED
    endlocal
    exit /b 1
)
echo [build] ok
endlocal
pause