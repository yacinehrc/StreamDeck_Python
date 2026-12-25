# Installe l'agent Y-LAB sur Windows, dans un PowerShell administrateur. ASCII uniquement.
param([string]$Server, [string]$Token, [switch]$Remove)
$ErrorActionPreference = 'Stop'
$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Write-Host 'Ouvre PowerShell en administrateur, puis relance.'; return }
$dir = "$env:ProgramFiles\YLabAgent"; $task = 'Y-LAB Agent'
Stop-ScheduledTask $task -ErrorAction SilentlyContinue
Unregister-ScheduledTask $task -Confirm:$false -ErrorAction SilentlyContinue
Start-Sleep 2
if ($Remove) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue; Write-Host 'Agent retire.'; return }
if (-not $Server) {
  # Lance depuis le dossier du dashboard : adresse et jeton sont dans sa configuration
  $cfg = Join-Path $PSScriptRoot 'data\config.json'
  if (-not (Test-Path $cfg)) { Write-Host 'Lance d abord Demarrer-Windows.bat, ou copie la commande affichee par le dashboard.'; return }
  $c = Get-Content $cfg -Raw | ConvertFrom-Json
  $Server = "http://127.0.0.1:$($c.port)"; $Token = $c.token
}
$Server = $Server.TrimEnd('/')
if ($Server -notmatch '^https?://[A-Za-z0-9.:-]+$' -or $Token -notmatch '^[0-9a-f]+$') { Write-Host 'Adresse ou jeton invalide.'; return }
New-Item $dir -ItemType Directory -Force | Out-Null
Invoke-WebRequest "$Server/agent.ps1" -OutFile "$dir\agent.ps1" -UseBasicParsing
Write-Host ''
Write-Host 'Temperatures du processeur, de la RAM et des disques USB (DAS) :'
Write-Host '  - LibreHardwareMonitor 0.9.6 (bibliotheque, telechargee sur GitHub)'
Write-Host '  - PawnIO, pilote de lecture des capteurs (winget, editeur namazso)'
Write-Host '  - smartmontools, lecture SMART des disques (winget)'
if ((Read-Host 'Les installer ? Cela accepte leurs licences. [O/n]') -notmatch '^[nN]') {
  try {
    $zip = "$env:TEMP\ylab-lhm.zip"
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest 'https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/download/v0.9.6/LibreHardwareMonitor.zip' -OutFile $zip -UseBasicParsing
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne '086D9F1B5A99E643EDC2CFAAAC16051685B551E4C5AC0B32A57C58C0E529C001') { throw 'fichier telecharge different de celui attendu' }
    Remove-Item "$dir\lib" -Recurse -Force -ErrorAction SilentlyContinue
    Expand-Archive $zip "$dir\lib" -Force
    Remove-Item $zip
  } catch { Write-Host "LibreHardwareMonitor non installe : $_" }
  foreach ($id in 'namazso.PawnIO', 'smartmontools.smartmontools') {
    try { winget install --id $id -e --silent --source winget --accept-package-agreements --accept-source-agreements } catch { Write-Host "winget indisponible : installe $id a la main." }
  }
}
$arg = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$dir\agent.ps1`" -Server $Server -Token $Token"
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument $arg
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask $task -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) -Settings $set -User 'SYSTEM' -RunLevel Highest | Out-Null
Start-ScheduledTask $task
Write-Host 'Agent installe. Le PC apparait dans le dashboard dans quelques secondes.'
Write-Host "Si une temperature manque, regarde $dir\erreur.txt (absent = pas d'erreur)."
