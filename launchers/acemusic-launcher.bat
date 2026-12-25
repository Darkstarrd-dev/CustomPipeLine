@echo off
setlocal

REM Lock RTX 3080 Ti (physical GPU 1). Never use GPU 0 (Tesla P100).
set "CUDA_DEVICE_ORDER=PCI_BUS_ID"
set "CUDA_VISIBLE_DEVICES=1"

set "ACE_HOME=%~dp0"
if "%ACE_HOME:~-1%"=="\" set "ACE_HOME=%ACE_HOME:~0,-1%"
set "ACE_MODELS=%ACE_HOME%\models"
set "ACE_OUT=%ACE_HOME%\outputs"
set "ACE_EXE=%USERPROFILE%\.local\bin\acemusic.exe"
set "ACEMUSIC_PYTHON=%LOCALAPPDATA%\acemusic\runtime\aa08b166a439088455bcf6385fd8620554ed506e1367fda634f69ef964dc845a\venv\Scripts\python.exe"

if not exist "%ACE_EXE%" (
    echo [ERROR] Not found: %ACE_EXE%
    pause
    exit /b 1
)
if not exist "%ACEMUSIC_PYTHON%" (
    echo [ERROR] Not found: %ACEMUSIC_PYTHON%
    pause
    exit /b 1
)
if not exist "%ACE_OUT%" mkdir "%ACE_OUT%"

echo ============================================================
echo   ACE Music V1 Flash (RTX 3080 Ti only, INT8)
echo   Models : %ACE_MODELS%
echo   Outputs: %ACE_OUT%
echo   Web/API: http://127.0.0.1:23765
echo ============================================================

"%ACE_EXE%" service start --models "%ACE_MODELS%" --out "%ACE_OUT%" --precision int8 %*
if errorlevel 1 (
    echo [ERROR] Failed to start ACE Music service.
    pause
    exit /b 1
)
echo.
echo Service is ready in the background.
echo   Web UI : http://127.0.0.1:23765
echo   Stop   : "%ACE_EXE%" service stop
echo   Status : "%ACE_EXE%" ps
endlocal
