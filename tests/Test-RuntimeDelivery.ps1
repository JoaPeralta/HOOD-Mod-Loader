[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$Setup,
 [Parameter(Mandatory=$true)][string]$OfficialArchive
)
$ErrorActionPreference='Stop'
$csc=Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$setupPath=(Resolve-Path -LiteralPath $Setup).ProviderPath
$archivePath=(Resolve-Path -LiteralPath $OfficialArchive).ProviderPath
$build=Join-Path (Split-Path -Parent $PSScriptRoot) 'build'
$work=Join-Path $build ('runtime-delivery-test-'+[Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$exe=Join-Path $work 'RuntimeDeliveryTests.exe'
& $csc /nologo /platform:x64 /target:exe /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll ("/out:"+$exe) (Join-Path $PSScriptRoot 'RuntimeDeliveryTests.cs')
if($LASTEXITCODE -ne 0){throw 'Runtime delivery test compilation failed.'}
& $exe $setupPath $archivePath $work
if($LASTEXITCODE -ne 0){throw 'Runtime delivery tests failed.'}
