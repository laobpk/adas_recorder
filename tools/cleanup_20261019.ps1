$ErrorActionPreference = 'Stop'
$workspace = 'C:\Users\17998\Documents\ChatGPT\New project 2'
$adb = 'C:\Users\17998\AppData\Local\Android\platform-tools\adb.exe'
$device = '192.168.10.103:46495'
$phoneRoot = '/sdcard/Android/data/com.example.adasrecorder/files/ADAS'
$keep = @('20261016_073745', '20261016_181748')
$localRemove = @('20261004_164955','20261004_180636','20261004_185618','20261005_102835','20261005_111322','20261012_074045','20261019_073505','20261019_201556')
$phoneRemove = @('20261005_111322','20261005_162749','20261005_162955','20261012_073704','20261012_073748','20261012_074045','20261016_190839','20261017_161353','20261019_073505','20261019_201556')
$report = Join-Path $workspace 'adas-recorder\reports\20261019_cleanup'
New-Item -ItemType Directory -Path $report -Force | Out-Null
$state = & $adb -s $device shell run-as com.example.adasrecorder cat shared_prefs/recording_status.xml
if ($LASTEXITCODE -ne 0 -or ($state -join '') -notmatch '<string name="state">IDLE</string>') { throw 'Device not idle' }
$before = @()
foreach ($id in $keep) {
    $video = Join-Path $workspace "$id\camera.mp4"
    if (!(Test-Path -LiteralPath $video)) { throw "Missing retained video $id" }
    $hash = (Get-FileHash -LiteralPath $video -Algorithm SHA256).Hash
    $phone = & $adb -s $device shell sha256sum "$phoneRoot/$id/camera.mp4"
    if ($LASTEXITCODE -ne 0 -or (($phone -split '\s+')[0]).ToUpperInvariant() -ne $hash) { throw "Retained video mismatch $id" }
    $before += [pscustomobject]@{session=$id;sha256=$hash;bytes=(Get-Item -LiteralPath $video).Length}
}
$before | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $report 'retained-before.json') -Encoding UTF8
$log = @()
foreach ($id in $localRemove) {
    if ($id -notmatch '^\d{8}_\d{6}$' -or $keep -contains $id) { throw 'Invalid deletion identifier' }
    $path = [IO.Path]::GetFullPath((Join-Path $workspace $id))
    if ([IO.Path]::GetDirectoryName($path) -ne $workspace) { throw 'Outside workspace' }
    if (!(Test-Path -LiteralPath $path)) { continue }
    if ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Reparse directory' }
    $files = @(Get-ChildItem -LiteralPath $path -Recurse -File)
    if (Get-ChildItem -LiteralPath $path -Recurse | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) { throw 'Nested reparse point' }
    $archive = Join-Path $report $id
    New-Item -ItemType Directory -Path $archive -Force | Out-Null
    foreach ($child in Get-ChildItem -LiteralPath $path) {
        if ($child.PSIsContainer -or $child.Name -in @('session.json','camera_capabilities.txt')) {
            Copy-Item -LiteralPath $child.FullName -Destination $archive -Recurse -Force
        }
    }
    $log += [pscustomobject]@{side='computer';path=$path;bytes=($files | Measure-Object Length -Sum).Sum;files=@($files | Select-Object Name,Length)}
    $log | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $report 'deletion-manifest.json') -Encoding UTF8
    Remove-Item -LiteralPath $path -Recurse -Force
}
foreach ($id in $phoneRemove) {
    if ($id -notmatch '^\d{8}_\d{6}$' -or $keep -contains $id) { throw 'Invalid phone deletion identifier' }
    $path = "$phoneRoot/$id"
    $canonical = (& $adb -s $device shell readlink -f $path).Trim()
    if ($LASTEXITCODE -ne 0 -or $canonical -ne "/storage/emulated/0/Android/data/com.example.adasrecorder/files/ADAS/$id") { throw "Unexpected phone path $canonical" }
    $size = & $adb -s $device shell du -sk $path
    if ($LASTEXITCODE -ne 0) { throw 'Phone size failed' }
    $log += [pscustomobject]@{side='phone';path=$canonical;sizeKiB=($size -split '\s+')[0]}
    $log | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $report 'deletion-manifest.json') -Encoding UTF8
    & $adb -s $device shell rm -rf -- $canonical
    if ($LASTEXITCODE -ne 0) { throw "Phone deletion failed $id" }
}
foreach ($item in $before) {
    $localHash = (Get-FileHash -LiteralPath (Join-Path $workspace ($item.session + '\camera.mp4'))).Hash
    $remoteHash = ((& $adb -s $device shell sha256sum "$phoneRoot/$($item.session)/camera.mp4") -split '\s+')[0]
    if ($localHash -ne $item.sha256 -or $remoteHash -ne $item.sha256) { throw 'Post-cleanup retained hash changed' }
}
& $adb -s $device shell ls $phoneRoot
$log | Select-Object side,path,bytes,sizeKiB | Format-Table -AutoSize
'PASS: retained videos identical on both devices before and after cleanup'
