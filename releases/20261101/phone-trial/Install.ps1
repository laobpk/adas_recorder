param([string]$Serial, [string]$Adb = 'adb', [switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$package = 'com.example.adasrecorder'
$manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'manifest.json') -Raw | ConvertFrom-Json
foreach ($file in $manifest.files) {
    $path = Join-Path $PSScriptRoot $file.name
    if (!(Test-Path -LiteralPath $path)) { throw "Missing file: $path" }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $file.sha256) { throw "Hash mismatch: $path" }
}
$devices = @(& $Adb devices)
if ($LASTEXITCODE -ne 0) { throw 'ADB unavailable. Install Android platform-tools or pass -Adb path.' }
$online = @($devices | Where-Object { $_ -match '^\S+\s+device$' } | ForEach-Object { ($_ -split '\s+')[0] })
if (!$Serial) {
    if ($online.Count -ne 1) { throw 'Connect exactly one authorized device, or supply -Serial.' }
    $Serial = $online[0]
}
if ($Serial -notin $online) { throw 'Selected device is not connected/authorized.' }
function Invoke-Adb {
    # Windows PowerShell treats adb's progress on stderr as ErrorRecord even on success.
    $savedPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = @(& $Adb -s $Serial @args 2>&1)
        $exitCode = $LASTEXITCODE
    } finally { $ErrorActionPreference = $savedPreference }
    if ($exitCode -ne 0) { throw "ADB failed: $($output -join ' ')" }
    return @($output | ForEach-Object { $_.ToString() })
}
$sdk = [int]((Invoke-Adb shell getprop ro.build.version.sdk) -join '')
$abis = (Invoke-Adb shell getprop ro.product.cpu.abilist) -join ''
if ($sdk -lt 26 -or $abis -notmatch 'arm64-v8a') { throw 'This trial package requires Android 8+ and arm64.' }
$installed = ((Invoke-Adb shell pm list packages $package) -join '') -match ('package:' + [regex]::Escape($package) + '$')
if (!$VerifyOnly -and $installed) {
    $hasPrefs = (Invoke-Adb shell run-as $package ls shared_prefs) -contains 'recording_status.xml'
    if ($hasPrefs) {
        [xml]$status = (Invoke-Adb shell run-as $package cat shared_prefs/recording_status.xml) -join "`n"
        $state = ($status.map.string | Where-Object { $_.name -eq 'state' }).InnerText
        if ($state -notin @('IDLE','ERROR')) { throw "Recording state is $state. Stop recording in the app first." }
    }
}
if (!$VerifyOnly) {
    Invoke-Adb install -r (Join-Path $PSScriptRoot 'ADASRecorder.apk') | Write-Output
    $remoteDir = "/sdcard/Android/data/$package/files"
    Invoke-Adb shell mkdir -p $remoteDir | Out-Null
    Invoke-Adb push (Join-Path $PSScriptRoot 'yolop-640.onnx') "$remoteDir/yolop-640.onnx" | Write-Output
}
$modelExpected = ($manifest.files | Where-Object { $_.name -eq 'yolop-640.onnx' }).sha256
$remote = (Invoke-Adb shell sha256sum "/sdcard/Android/data/$package/files/yolop-640.onnx") -join ''
if (($remote -split '\s+')[0] -ne $modelExpected) { throw 'Installed model SHA256 mismatch.' }
$apkRemote = ((Invoke-Adb shell pm path $package) | Where-Object { $_ -match '/base.apk$' } | Select-Object -First 1) -replace '^package:', ''
if (!$apkRemote) { throw 'Installed APK not found.' }
$apkHash = ((Invoke-Adb shell sha256sum $apkRemote) -join '' -split '\s+')[0]
$apkExpected = ($manifest.files | Where-Object { $_.name -eq 'ADASRecorder.apk' }).sha256
if ($apkHash -ne $apkExpected) { throw 'Installed APK differs from this package.' }
Write-Output "PASS: $Serial APK and model SHA256 verified. Existing recordings/settings preserved."
Write-Output 'Open ADAS Recorder manually. Grant permissions, enable low-frequency observation, then START.'
