@echo off
rem Lanzador de Forja para Windows: funciona desde cualquier carpeta (p. ej. un proyecto de juego).
rem scripts\setup.ps1 lo pone en el PATH y define FORJA_HOME.
setlocal
if "%FORJA_HOME%"=="" set "FORJA_HOME=%~dp0.."
set "PY=%FORJA_HOME%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
set "PYTHONPATH=%FORJA_HOME%;%PYTHONPATH%"
"%PY%" -m forja %*
