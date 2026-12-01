@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

rem Ambiente virtual local por maquina (fora do Google Drive: nao sincroniza milhares de arquivos
rem na nuvem e nao conflita entre PCs com caminhos de Python diferentes).
set "VENV_DIR=%LOCALAPPDATA%\BiazziTech\lora_meggido_venv"

echo ==========================================================
echo   LoRA Lab - Preparador Local
echo   Ambiente Python: "%VENV_DIR%"
echo ==========================================================

if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo [1/2] Criando ambiente virtual leve em "%VENV_DIR%"...
    python -m venv "%VENV_DIR%"
)
rem Instala (ou completa) as bibliotecas se faltarem: um preparo interrompido deixa o python.exe sem elas
"%VENV_DIR%\Scripts\python.exe" -c "import cv2, PIL, numpy" >nul 2>&1
if errorlevel 1 (
    echo [1/2] Instalando OpenCV, Pillow e numpy em "%VENV_DIR%"...
    "%VENV_DIR%\Scripts\python.exe" -m pip install --no-cache-dir --upgrade pip
    "%VENV_DIR%\Scripts\python.exe" -m pip install --no-cache-dir -r requirements-local.txt
)

echo.
echo [2/2] Rodando preparador de dataset...
if "%~1"=="" (
    "%VENV_DIR%\Scripts\python.exe" prep_dataset.py --help
) else (
    "%VENV_DIR%\Scripts\python.exe" prep_dataset.py %*
)
pause
