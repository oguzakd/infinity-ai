[CmdletBinding()]
param([int]$BackendPort = 8000)
$ErrorActionPreference = 'Stop'
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$($env:SystemDrive)'"
$python = Get-Command py -ErrorAction SilentlyContinue
if (-not $python) { $python = Get-Command python -ErrorAction SilentlyContinue }
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
$pythonVersion = 'unverified'
if ($python) {
  if ($python.Name -eq 'py.exe' -or $python.Name -eq 'py') {
    foreach ($selector in @('-3.14','-3.12','-3.11')) {
      $candidate = & $python.Source $selector --version 2>$null
      if ($LASTEXITCODE -eq 0) { $pythonVersion = ($candidate | Out-String).Trim(); break }
    }
  } else { $pythonVersion = (& $python.Source --version 2>&1 | Out-String).Trim() }
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$listeners = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Sort-Object LocalPort,LocalAddress | Select-Object LocalAddress,LocalPort,OwningProcess)
$webSites = @()
Import-Module WebAdministration -ErrorAction SilentlyContinue
if (Get-Command Get-Website -ErrorAction SilentlyContinue) { $webSites = @(Get-Website | Select-Object Name,State,@{Name='Bindings';Expression={($_.Bindings.Collection | ForEach-Object { $_.bindingInformation }) -join ';'}}) }
$firewallProfiles = @(Get-NetFirewallProfile -ErrorAction SilentlyContinue | Select-Object Name,Enabled,DefaultInboundAction,DefaultOutboundAction)
$firewallAllowRules = @(Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow -ErrorAction SilentlyContinue | Select-Object -First 100 DisplayName,Profile,PolicyStoreSourceType)
$ollamaModels = if ($ollama) { @(& $ollama.Source list 2>$null | Select-Object -Skip 1) } else { @() }
[pscustomobject]@{
  OS = $os.Caption
  Version = $os.Version
  Build = $os.BuildNumber
  CPU = $cpu.Name
  LogicalProcessors = $cpu.NumberOfLogicalProcessors
  MemoryGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
  SystemDriveFreeGB = [math]::Round($disk.FreeSpace / 1GB, 1)
  PythonCommand = if ($python) { $python.Source } else { 'missing' }
  PythonVersion = $pythonVersion
  Git = [bool](Get-Command git -ErrorAction SilentlyContinue)
  Ollama = if ($ollama) { $ollama.Source } else { 'missing' }
  OllamaLoopback = [bool](Test-NetConnection 127.0.0.1 -Port 11434 -InformationLevel Quiet -WarningAction SilentlyContinue)
  BackendPortListeners = @(Get-NetTCPConnection -State Listen -LocalPort $BackendPort -ErrorAction SilentlyContinue | Select-Object LocalAddress, LocalPort, OwningProcess)
  ExistingListeners = $listeners
  ExistingWebSites = $webSites
  FirewallProfiles = $firewallProfiles
  EnabledInboundAllowRulesFirst100 = $firewallAllowRules
  OllamaModels = $ollamaModels
  CurrentIdentity = $identity.Name
  IsAdministrator = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
  TurkishVoices = @()
} | ConvertTo-Json -Depth 5
if (Get-Command Get-Culture -ErrorAction SilentlyContinue) {
  try {
    Add-Type -AssemblyName System.Speech
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $voices = @($synth.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'tr-TR' } | ForEach-Object {
      [pscustomobject]@{ Name = $_.VoiceInfo.Name; Culture = $_.VoiceInfo.Culture.Name; Gender = $_.VoiceInfo.Gender.ToString() }
    })
    $synth.Dispose()
    $voices | ConvertTo-Json -Depth 3
  } catch { Write-Warning 'Could not enumerate SAPI voices for the current identity.' }
}
if ($os.Caption -notmatch 'Windows Server 2022') { Write-Warning 'Target is not Windows Server 2022; verify compatibility before deployment.' }
if (-not $python) { Write-Error 'Python 3.14, 3.12, or 3.11 is required.'; exit 2 }
if ($pythonVersion -notmatch '^Python 3\.(11|12|14)\.') { Write-Error "No supported Python 3.14, 3.12, or 3.11 runtime found. Installed Python 3.15 is not yet verified. Reported version: $pythonVersion"; exit 2 }
