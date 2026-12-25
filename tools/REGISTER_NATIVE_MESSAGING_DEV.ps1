# Explicitly invoked developer tool, never auto-run by setup or HUD.
param([Parameter(Mandatory=$true)][string]$HostExe,[string[]]$ExtensionId=@(),[string]$ProfileScope,[switch]$Remove)
$ErrorActionPreference='Stop'
$name='ua.od.nat.nathud'
$keys=@("HKCU:\Software\Google\Chrome\NativeMessagingHosts\$name","HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\$name")
$full=[IO.Path]::GetFullPath($HostExe)
if ([IO.Path]::GetFileName($full) -ne 'nathud-nmh.exe') {throw 'Expected nathud-nmh.exe'}
$manifest=Join-Path (Split-Path $full -Parent) "$name.json"
$scopeFile=[IO.Path]::ChangeExtension($manifest,'scope')
if($Remove){
    foreach($key in $keys){if(Test-Path $key){if((Get-Item $key).GetValue('') -eq $manifest){Remove-Item -LiteralPath $key}}}
    if(Test-Path -LiteralPath $scopeFile){Remove-Item -LiteralPath $scopeFile}
    return
}
if($ProfileScope -cnotmatch '^[0-9a-f]{32}$'){throw 'Specify -ProfileScope from tools/print_profile_scope.py'}
if((Test-Path -LiteralPath $scopeFile) -and ([IO.File]::ReadAllText($scopeFile).Trim() -cne $ProfileScope)){throw 'Existing registration belongs to another profile. Remove it explicitly first.'}
if(-not (Test-Path -LiteralPath $full -PathType Leaf)){throw 'Host EXE does not exist'}
if($ExtensionId.Count -lt 1 -or $ExtensionId.Count -gt 8){throw 'Specify 1-8 exact installed extension IDs'}
foreach($id in $ExtensionId){if($id -cnotmatch '^[a-p]{32}$'){throw 'Invalid extension ID'}}
foreach($key in $keys){if((Test-Path $key) -and (Get-Item $key).GetValue('') -ne $manifest){throw "Existing different host registration: $key"}}
$data=@{name=$name;description='NatHUD explicit local pairing';path=$full;type='stdio';allowed_origins=@($ExtensionId|ForEach-Object{"chrome-extension://$_/"})}
[IO.File]::WriteAllText($manifest,($data|ConvertTo-Json -Depth 4),[Text.UTF8Encoding]::new($false))
[IO.File]::WriteAllText($scopeFile,$ProfileScope,[Text.UTF8Encoding]::new($false))
foreach($key in $keys){New-Item -Path $key -Force|Out-Null;Set-Item -Path $key -Value $manifest}
Write-Host 'DEV host registered (protocol v2, extension 0.4.0+). Launch isolated NatHUD with NATHUD_NATIVE_PAIRING_DEV=1. No production registration was replaced.'
