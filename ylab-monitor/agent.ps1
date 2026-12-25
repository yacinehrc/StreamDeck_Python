# Agent Y-LAB pour Windows 10/11 (PowerShell 5.1). ASCII uniquement dans ce fichier.
# Usage : agent.ps1 -Server http://SERVEUR:8099 -Token JETON     (-Print : affiche une mesure)
param([string]$Server, [string]$Token, [switch]$Print)
$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'

$os = Get-CimInstance Win32_OperatingSystem
$cs = Get-CimInstance Win32_ComputerSystem
$cpuInfo = Get-CimInstance Win32_Processor | Select-Object -First 1
$product = "$($cs.Model)".Trim()
if ($product -match 'To be filled|System Product|Default string|^MS-' -or -not $product) { $product = '' }
$smart = @("$env:ProgramFiles\smartmontools\bin\smartctl.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$script:pc = $null
$lib = Join-Path $PSScriptRoot 'lib\LibreHardwareMonitorLib.dll'
if (Test-Path $lib) {
  try {
    # Les dependances de la bibliotheque sont cherchees dans son dossier, quelle que soit la version demandee
    Add-Type -TypeDefinition @'
using System; using System.IO; using System.Reflection;
public static class YlabResolver {
  static string dir;
  public static void Init(string d) { dir = d; AppDomain.CurrentDomain.AssemblyResolve += Find; }
  static Assembly Find(object s, ResolveEventArgs a) {
    string p = Path.Combine(dir, new AssemblyName(a.Name).Name + ".dll");
    return File.Exists(p) ? Assembly.LoadFrom(p) : null;
  }
}
'@ -ErrorAction Stop
    [YlabResolver]::Init((Split-Path $lib))
    Add-Type -Path $lib -ErrorAction Stop
    $script:pc = New-Object LibreHardwareMonitor.Hardware.Computer
    $script:pc.IsCpuEnabled = $true; $script:pc.IsMotherboardEnabled = $true; $script:pc.IsMemoryEnabled = $true
    $script:pc.IsGpuEnabled = -not (Get-Command nvidia-smi.exe)
    $script:pc.Open()
  } catch { $script:pc = $null; "$(Get-Date) capteurs : $_" | Out-File (Join-Path $PSScriptRoot 'erreur.txt') }
}
$script:slow = $null; $script:slowAt = [DateTime]::MinValue
$script:net = $null; $script:netAt = $null

function Get-Slow {
  # Disques physiques et SMART : toutes les 5 minutes seulement
  if (((Get-Date) - $script:slowAt).TotalSeconds -gt 300) {
    $script:slowAt = Get-Date
    $script:slow = @(Get-PhysicalDisk | ForEach-Object {
      $t = ($_ | Get-StorageReliabilityCounter).Temperature
      $sleep = $false
      if (-not ($t -gt 0 -and $t -lt 130) -and $smart) {
        # Boitier USB (DAS). "-n standby" laisse dormir un disque arrete
        foreach ($type in 'auto', 'sat', 'sat,12', 'usbjmicron') {
          $j = (& $smart -n standby -A -j -d $type "/dev/pd$($_.DeviceId)") -join "`n"
          if ($j -match 'in standby mode') { $sleep = $true; break }
          $t = ($j | ConvertFrom-Json).temperature.current
          if ($t -gt 0) { break }
        }
      }
      $kind = "$($_.MediaType)"; if ("$($_.BusType)" -eq 'NVMe') { $kind = 'NVMe' }
      if ($kind -eq 'Unspecified') { $kind = '' }
      @{ dev = "$($_.DeviceId)"; model = "$($_.FriendlyName)"; size = [double]$_.Size; kind = $kind
         usb = ("$($_.BusType)" -eq 'USB'); sleep = $sleep; c = $(if ($t -gt 0 -and $t -lt 130) { [double]$t } else { $null }) }
    })
  }
  $script:slow
}

function Get-Gpu {
  $exe = (Get-Command nvidia-smi.exe).Source
  if (-not $exe) { return }
  & $exe '--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw' '--format=csv,noheader,nounits' | ForEach-Object {
    $f = $_ -split ',' | ForEach-Object { $_.Trim() }
    if ($f.Count -eq 6) {
      $v = $f[1..5] | ForEach-Object { if ($_ -match '^[\d.]+$') { [double]::Parse($_, [Globalization.CultureInfo]::InvariantCulture) } else { 0 } }
      @{ name = $f[0]; pct = $v[0]; mem_used = $v[1] * 1MB; mem_total = $v[2] * 1MB; c = $v[3]; watts = $v[4] }
    }
  }
}

function Read-LhmNode($node, $hardware, $parent) {
  $isTemp = ($node.Type -eq 'Temperature') -or ("$($node.SensorId)" -match '/temperature/')
  if ($isTemp -and "$($node.Value)" -match '(-?\d+([.,]\d+)?)') {
    $c = [double]::Parse($Matches[1].Replace(',', '.'), [Globalization.CultureInfo]::InvariantCulture)
    if ($c -gt 0 -and $c -lt 130) { @{ comp = $hardware; name = "$($node.Text)"; c = [math]::Round($c, 1); disk = '' } }
  }
  foreach ($k in $node.Children) { Read-LhmNode $k $parent "$($node.Text)" }
}

function Read-Hardware($h, $out) {
  $h.Update()
  $comp = switch -regex ("$($h.HardwareType)") { '^Cpu' { 'Processeur' } '^Memory' { 'RAM' } '^Gpu' { 'Carte graphique' } default { 'Carte mere' } }
  if ($comp -eq 'Carte mere') { $comp = 'Carte m' + [char]0xE8 + 're' }
  foreach ($s in $h.Sensors) {
    if ($null -eq $s.Value) { continue }
    $v = [double]$s.Value; $n = "$($s.Name)"
    switch ("$($s.SensorType)") {
      'Temperature' { if ($v -gt 5 -and $v -lt 125 -and $n -notmatch 'Distance|Limit|Resolution|Average|Critical') {
          [void]$out.temps.Add(@{ comp = $comp; name = $n; c = [math]::Round($v, 1); disk = '' }) } }
      'Fan' { if ($v -gt 0) { [void]$out.fans.Add(@{ name = $n; rpm = [math]::Round($v) }) } }
      'Power' { if ($comp -eq 'Processeur' -and $n -match '^(CPU )?Package$') { $out.watts = [math]::Round($v, 1) } }
    }
  }
  foreach ($k in $h.SubHardware) { Read-Hardware $k $out }
}

function Get-Sensors {
  $out = @{ temps = New-Object Collections.ArrayList; fans = New-Object Collections.ArrayList; watts = $null }
  if ($script:pc) { foreach ($h in $script:pc.Hardware) { try { Read-Hardware $h $out } catch { } } }
  $out
}

function Get-LhmTemps {
  # LibreHardwareMonitor : Options > Remote Web Server > Run
  $d = Invoke-RestMethod 'http://127.0.0.1:8085/data.json' -TimeoutSec 2
  if ($d) { Read-LhmNode $d '' '' }
}

function Get-Sample {
  $os = Get-CimInstance Win32_OperatingSystem
  $perf = @(Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor)
  $total = ($perf | Where-Object Name -eq '_Total').PercentProcessorTime
  $cores = @($perf | Where-Object Name -ne '_Total' | Sort-Object { [int]$_.Name } | ForEach-Object { [double]$_.PercentProcessorTime })
  $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object { $_.RouteMetric + $_.InterfaceMetric } | Select-Object -First 1
  $main = Get-NetAdapter -InterfaceIndex $route.InterfaceIndex
  $others = @(Get-NetAdapter -Physical | Where-Object { $_.MacAddress -and $_.PhysicalMediaType -eq '802.3' })
  $macs = @(@($main.MacAddress) + @($others.MacAddress) | Where-Object { $_ } | Select-Object -Unique)
  $ip = (Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 | Select-Object -First 1).IPAddress
  $st = $main | Get-NetAdapterStatistics; $now = Get-Date; $rx = 0; $tx = 0
  if ($script:net -and $st) {
    $dt = [math]::Max(($now - $script:netAt).TotalSeconds, 0.1)
    $rx = [math]::Max(0, ($st.ReceivedBytes - $script:net.ReceivedBytes) / $dt)
    $tx = [math]::Max(0, ($st.SentBytes - $script:net.SentBytes) / $dt)
  }
  $script:net = $st; $script:netAt = $now
  $gpu = @(Get-Gpu); $disks = @(Get-Slow); $sens = Get-Sensors; $lhm = @()
  if (-not $sens.temps.Count) { $lhm = @(Get-LhmTemps) }
  $temps = @($sens.temps) + $lhm
  if (-not $lhm.Count) {
    # Sans capteurs installes, Windows ne donne pas la temperature du processeur
    $temps += @($gpu | Where-Object { $_.c } | ForEach-Object { @{ comp = 'Carte graphique'; name = $_.name; c = $_.c; disk = '' } })
    $temps += @($disks | Where-Object { $_.c } | ForEach-Object { @{ comp = 'Disque'; name = $_.model; c = $_.c; disk = $_.dev } })
  }
  $fs = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Where-Object Size | ForEach-Object {
    @{ mount = $_.DeviceID; label = "$($_.VolumeName)"; fs = $_.FileSystem; total = [double]$_.Size; used = [double]($_.Size - $_.FreeSpace) } })
  $up = ((Get-Date) - $os.LastBootUpTime).TotalSeconds
  @{ agent = 'windows'; host = $env:COMPUTERNAME; os = $os.Caption; kernel = $os.Version; product = $product
     macs = $macs; ip = $ip; uptime = $up; lhm = [bool]@($temps | Where-Object { $_.comp -notin "Carte graphique", "Disque" }).Count
     cpu = @{ model = ($cpuInfo.Name -replace '\((R|TM)\)|CPU|@.*', '').Trim(); pct = [double]$total; cores = $cores; load = @() }
     mem = @{ total = [double]$os.TotalVisibleMemorySize * 1024; used = [double]($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) * 1024 }
     temps = $temps; fans = @($sens.fans); disks = $disks; fs = $fs; gpu = $gpu; watts = $sens.watts; containers = @()
     net = @{ iface = "$($main.Name)"; mbps = [math]::Round($main.ReceiveLinkSpeed / 1e6); rx = $rx; tx = $tx } }
}

if ($Print) { Get-Sample | Out-Null; Start-Sleep 1; Get-Sample | ConvertTo-Json -Depth 5; return }
[Net.WebRequest]::DefaultWebProxy = $null
$wait = 2
while ($true) {
  Start-Sleep -Seconds $wait
  $wait = 15
  try {
    $body = [Text.Encoding]::UTF8.GetBytes((Get-Sample | ConvertTo-Json -Depth 5 -Compress))
    $r = Invoke-RestMethod "$($Server.TrimEnd('/'))/api/push" -Method Post -Body $body -ContentType 'application/json' -Headers @{ 'X-Token' = $Token } -TimeoutSec 10 -ErrorAction Stop
    if ($r.interval) { $wait = [math]::Min([math]::Max([int]$r.interval, 2), 60) }
  } catch { }
}
