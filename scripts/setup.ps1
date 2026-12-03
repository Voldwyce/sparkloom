# Prepara Forja en Windows: entorno de Python, dependencias y forja.toml.
# Uso (PowerShell, desde la carpeta del repo):  .\scripts\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Instala Python 3.11 o superior (python.org) y vuelve a ejecutar." -ForegroundColor Red
    exit 1
}
python -c "import sys; assert sys.version_info >= (3, 11), 'Necesitas Python 3.11+'"

if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip | Out-Null
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (-not (Test-Path forja.toml)) {
    Copy-Item forja.example.toml forja.toml
    Write-Host "Creado forja.toml: revisa las rutas de Blender y ComfyUI." -ForegroundColor Yellow
}

# Ruta típica de Blender: la sugiere si existe
$blender = Get-ChildItem "C:\Program Files\Blender Foundation" -Recurse -Filter blender.exe -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if ($blender) { Write-Host "Blender encontrado: $($blender.FullName)" -ForegroundColor Green }

# Comando `forja` disponible en cualquier carpeta (también desde un proyecto de juego)
$home_forja = (Get-Location).Path
[Environment]::SetEnvironmentVariable("FORJA_HOME", $home_forja, "User")
$bin = Join-Path $home_forja "bin"
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (-not ($userPath -split ";" | Where-Object { $_ -eq $bin })) {
    [Environment]::SetEnvironmentVariable("Path", "$userPath;$bin", "User")
    Write-Host "Añadido $bin al PATH: abre una terminal nueva para usar 'forja'." -ForegroundColor Yellow
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "Opcional: instala ffmpeg para sonido y tráilers (winget install Gyan.FFmpeg)." -ForegroundColor Yellow
}

# spritefx (MIT): efectos visuales de pixel art de calidad, como motor de `forja vfx`
if (-not (Test-Path externos\spritefx)) {
    New-Item -ItemType Directory -Force externos | Out-Null
    git clone --depth 1 https://github.com/HoangLong256/spritefx externos\spritefx
}
if (-not (Test-Path externos\spritefx\.venv)) {
    python -m venv externos\spritefx\.venv
    & externos\spritefx\.venv\Scripts\python.exe -m pip install -e externos\spritefx | Out-Null
}

# Navegador para probar juegos web (si falla, Forja usa Chrome o Edge instalados)
& .\.venv\Scripts\python.exe -m playwright install chromium 2>$null

# Modelos web ligeros: gltf-transform (Node) y KTX-Software para texturas KTX2
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Host "Opcional: instala Node.js (winget install OpenJS.NodeJS.LTS) para juegos web y optimizar modelos" -ForegroundColor Yellow
}
if (-not (Get-Command ktx -ErrorAction SilentlyContinue)) {
    Write-Host "Opcional: KTX-Software (github.com/KhronosGroup/KTX-Software/releases) para texturas KTX2 en juegos web" -ForegroundColor Yellow
}

& .\.venv\Scripts\python.exe -m pytest -q
Write-Host "Gratis: retopología en quads con 'forja herramienta qremeshify' y Aseprite compilado con 'forja herramienta aseprite --deps' (10-30 min)." -ForegroundColor Yellow
Write-Host "`nSiguiente paso: exporta los workflows (workflows\README.md) y ejecuta:" -ForegroundColor Cyan
Write-Host "  forja doctor"
