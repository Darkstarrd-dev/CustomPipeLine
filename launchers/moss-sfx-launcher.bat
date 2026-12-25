@echo off
setlocal

REM Lock RTX 3080 Ti (physical GPU 1). Never use GPU 0 (Tesla P100).
set "CUDA_DEVICE_ORDER=PCI_BUS_ID"
set "CUDA_VISIBLE_DEVICES=1"

set "SFX_HOME=%~dp0"
if "%SFX_HOME:~-1%"=="\" set "SFX_HOME=%SFX_HOME:~0,-1%"
set "SFX_BIN=%SFX_HOME%\build\bin\Release\audiocpp_server.exe"
set "SFX_MODEL=%SFX_HOME%\models\moss-soundeffect-v2-q8_0.gguf"
set "SFX_PORT=23770"

if not exist "%SFX_BIN%" (
    echo [ERROR] Not found: %SFX_BIN%
    pause
    exit /b 1
)
if not exist "%SFX_MODEL%" (
    echo [ERROR] Not found: %SFX_MODEL%
    pause
    exit /b 1
)

echo ============================================================
echo   MOSS-SoundEffect v2 (RTX 3080 Ti only, CUDA sm_86, Q8_0)
echo   Model  : %SFX_MODEL%
echo   Web/API: http://127.0.0.1:%SFX_PORT%
echo   Stop   : Press Ctrl+C in this window to release GPU.
echo ============================================================

"%SFX_BIN%" --backend cuda --host 127.0.0.1 --port %SFX_PORT% --model "%SFX_MODEL%" --family moss_soundeffect --task gen %*
endlocal
