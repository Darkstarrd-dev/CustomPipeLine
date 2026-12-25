@echo off
chcp 65001 >nul
set CUDA_DEVICE_ORDER=PCI_BUS_ID
set CUDA_VISIBLE_DEVICES=1
set TELA_MODELS=C:\00Pipeline\Tela\models
set TELA_PORT=18083
echo [GPU Lock] CUDA_DEVICE_ORDER=PCI_BUS_ID, CUDA_VISIBLE_DEVICES=1 (NVIDIA GeForce RTX 3080 Ti Only)
echo [Models]   TELA_MODELS=%TELA_MODELS%
echo [Port]     TELA_PORT=%TELA_PORT% (Studio fixed port; 8080 reserved for local inference service)
call "%~dp0启动Tela创作中台.bat"
