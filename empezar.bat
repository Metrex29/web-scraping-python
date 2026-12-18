@echo off
setlocal
cd /d "%~dp0"
title Practica de web scraping
echo.
echo  Practica de web scraping
echo  ------------------------

set "PY="
python --version >nul 2>nul && set "PY=python"
if not defined PY (
  py -3 --version >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  echo.
  echo  No encuentro Python en este ordenador.
  echo  Instalalo con este comando, cierra esta ventana y abre empezar.bat otra vez:
  echo.
  echo      winget install Python.Python.3.12
  echo.
  pause
  exit /b 1
)

if not exist ".venv\listo.txt" (
  echo.
  echo  Preparando todo. Solo pasa la primera vez y tarda un par de minutos...
  %PY% -m venv .venv
  if errorlevel 1 goto :error
  ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements-web.txt
  if errorlevel 1 goto :error
  echo ok> ".venv\listo.txt"
)

echo.
echo  Abriendo la practica en el navegador: http://127.0.0.1:5000
echo  Para pararla, cierra esta ventana.
echo.
".venv\Scripts\python.exe" app.py
goto :fin

:error
echo.
echo  Algo ha fallado al preparar el entorno. Comprueba que tienes internet y vuelve a probar.
echo  Si sigue fallando, borra la carpeta .venv y abre empezar.bat otra vez.

:fin
pause
