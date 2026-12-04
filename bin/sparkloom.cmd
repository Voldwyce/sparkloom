@echo off
rem Lanzador de Sparkloom para Windows: funciona desde cualquier carpeta (p. ej. un proyecto de juego).
rem scripts\setup.ps1 lo pone en el PATH y define SPARKLOOM_HOME.
setlocal
if "%SPARKLOOM_HOME%"=="" set "SPARKLOOM_HOME=%~dp0.."
set "PY=%SPARKLOOM_HOME%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
set "PYTHONPATH=%SPARKLOOM_HOME%;%PYTHONPATH%"
"%PY%" -m sparkloom %*
