# Gera dist\PhoneRemote.exe e dist\PhoneRemote-Setup.exe (requer Python 3.10+ e Inno Setup 6).
param([switch]$SkipInstaller)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)

python -m pip install -r requirements.txt -r requirements-build.txt
if ($LASTEXITCODE) { throw "falha ao instalar dependências" }
python packaging/make_icon.py
$version = (python -c "from agent import __version__; print(__version__)").Trim()
python -m PyInstaller packaging/phone-remote.spec --noconfirm --distpath dist --workpath build
if ($LASTEXITCODE) { throw "falha no PyInstaller" }
.\dist\PhoneRemote.exe --version
.\dist\PhoneRemote.exe --check-bundle
if ($LASTEXITCODE) { throw "o executável não contém o painel (static)" }

if (-not $SkipInstaller) {
  $iscc = Get-Command iscc -ErrorAction SilentlyContinue
  if ($iscc) { $iscc = $iscc.Source } else { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
  & $iscc "/DAppVersion=$version" packaging\installer.iss
  if ($LASTEXITCODE) { throw "falha no Inno Setup" }
  Write-Host "Instalador: dist\PhoneRemote-Setup.exe"
}
