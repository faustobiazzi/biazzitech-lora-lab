@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo ==========================================================
echo   LoRA Lab - projetos, personagens, lore e LoRAs
echo   http://127.0.0.1:9191   (feche esta janela para sair)
echo   Para o assistente de IA, deixe o BiazziTech AI Studio aberto.
echo ==========================================================
python lab_server.py %*
if errorlevel 1 pause
