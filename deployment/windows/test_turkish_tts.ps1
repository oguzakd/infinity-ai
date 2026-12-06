param(
  [string]$OutputPath = (Join-Path $env:TEMP 'infinity-turkish-tts-check.wav')
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  $voices = @($synth.GetInstalledVoices() | Where-Object {
    $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'tr-TR'
  })
  if ($voices.Count -eq 0) {
    Write-Error 'No enabled tr-TR speech voice is installed. Add a Turkish speech voice in Windows language settings and rerun.'
    exit 2
  }
  $voices | ForEach-Object {
    [pscustomobject]@{ Name = $_.VoiceInfo.Name; Culture = $_.VoiceInfo.Culture.Name; Gender = $_.VoiceInfo.Gender.ToString(); Age = $_.VoiceInfo.Age.ToString() }
  } | Format-Table -AutoSize
  $female = @($voices | Where-Object { $_.VoiceInfo.Gender.ToString() -eq 'Female' })
  $selected = if ($female.Count -gt 0) { $female[0] } else { $voices[0] }
  $synth.SelectVoice($selected.VoiceInfo.Name)
  $synth.SetOutputToWaveFile($OutputPath)
  $synth.Speak('Merhaba. Türkçe ses doğrulama denemesi başarılı.')
  $synth.SetOutputToNull()
  Write-Output "Generated WAV with $($selected.VoiceInfo.Name): $OutputPath"
}
finally { $synth.Dispose() }
