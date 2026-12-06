[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$OutputDirectory,
 [Parameter(Mandatory=$true)][string]$PayloadZip,
 [ValidateSet('1.5.0-dev','1.5.0-dev-qa')][string]$Version='1.5.0-dev-qa',
 [switch]$ExternalRuntime
)
$ErrorActionPreference='Stop'
if (($Version -eq '1.5.0-dev') -ne $ExternalRuntime.IsPresent) {
 throw 'Version 1.5.0-dev requires the external-runtime payload. Bundled-runtime builds are private QA only.'
}
function Read-IdentityEntry($Archive,[string]$Name) {
 $entries=@($Archive.Entries | Where-Object { $_.FullName -ieq $Name })
 if($entries.Count -ne 1 -or $entries[0].FullName -cne $Name -or
    $entries[0].Length -lt 1 -or $entries[0].Length -gt 65536) {
  throw "Expected one bounded payload identity entry: $Name"
 }
 $reader=[IO.BinaryReader]::new($entries[0].Open())
 try { $bytes=$reader.ReadBytes(65537) } finally { $reader.Dispose() }
 if($bytes.Length -ne $entries[0].Length){throw "Invalid payload identity entry size: $Name"}
 $sha=[Security.Cryptography.SHA256]::Create()
 try { $hash=[BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-','').ToLowerInvariant() }
 finally { $sha.Dispose() }
 [pscustomobject]@{Text=[Text.UTF8Encoding]::new($false,$true).GetString($bytes); Hash=$hash}
}

Add-Type -AssemblyName System.IO.Compression,System.IO.Compression.FileSystem
$zip=(Resolve-Path -LiteralPath $PayloadZip).ProviderPath
# Keep the inspected payload read-locked until the compiler has embedded it.
$payloadStream=[IO.File]::Open($zip,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
try {
 $payload=[IO.Compression.ZipArchive]::new($payloadStream,[IO.Compression.ZipArchiveMode]::Read,$true)
 try {
  $productVersion=$Version -creplace '-qa$',''
  $engine=Read-IdentityEntry $payload 'engine.py'
  $versionMatches=[regex]::Matches($engine.Text,'(?m)^LOADER_VERSION="([^"\r\n]+)"\r?$')
  if($versionMatches.Count -ne 1 -or $versionMatches[0].Groups[1].Value -cne $productVersion -or
     [regex]::Matches($engine.Text,'(?m)^[\t ]*LOADER_VERSION[\t ]*=').Count -ne 1) {
   throw "Payload product version does not match $productVersion."
  }
  $contract=Read-IdentityEntry $payload 'core/integrity.json'
  $pins=ConvertFrom-Json -InputObject $contract.Text
  $loader=Read-IdentityEntry $payload 'loader.py'
  $pin=[regex]::Matches($loader.Text,'(?m)^CORE_PIN="([a-f0-9]{64})"\r?$')
  if($pins.'engine.py' -cne $engine.Hash -or $pin.Count -ne 1 -or
     $pin[0].Groups[1].Value -cne $contract.Hash) {
   throw 'Payload product version is not bound to the loader integrity manifest.'
  }
  if($ExternalRuntime) {
   $entries=@($payload.Entries | ForEach-Object FullName)
   if(@($entries | Where-Object { $_ -eq 'runtime/python314._pth' }).Count -ne 1 -or
      @($entries | Where-Object { ($_ -like 'runtime/*' -and $_ -ne 'runtime/python314._pth') -or
                          $_ -match '\.(exe|dll|pyd|zip|cat|pck)$' }).Count -ne 0) {
    throw 'External-runtime payload unexpectedly contains a runtime binary or archive.'
   }
  }
 } finally {$payload.Dispose()}
$external=if($ExternalRuntime){'true'}else{'false'}
$csc=Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if(-not(Test-Path -LiteralPath $csc -PathType Leaf)){throw 'The Windows .NET Framework x64 C# compiler is required for the build host only.'}
$out=$ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$build=[IO.Path]::GetFullPath((Join-Path (Split-Path -Parent $PSScriptRoot) 'build'))
if (-not [string]::Equals([IO.Path]::GetDirectoryName($out),$build,[StringComparison]::OrdinalIgnoreCase)) {
 throw 'Put the output in a new direct child of build/.'
}
[IO.Directory]::CreateDirectory($build)|Out-Null
if ((Get-Item -LiteralPath $build -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Linked build directory is not supported.' }
if(Test-Path -LiteralPath $out){throw 'Output directory already exists.'}
[IO.Directory]::CreateDirectory($out)|Out-Null
$flags=@('/nologo','/optimize+','/platform:x64','/target:winexe',('/win32manifest:'+(Join-Path $PSScriptRoot 'App.manifest')),'/reference:System.dll','/reference:System.Core.dll','/reference:System.Drawing.dll','/reference:System.Windows.Forms.dll','/reference:System.Web.Extensions.dll','/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll')
$common=Join-Path $PSScriptRoot 'Common.cs'
 $hash=(Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLowerInvariant()
 $identity=Join-Path $out ('ReleaseIdentity-'+[Guid]::NewGuid().ToString('N')+'.cs')
 $fileVersion=($Version -replace '^([0-9]+\.[0-9]+\.[0-9]+).*$','$1')+'.0'
 $source=@(
   '[assembly: System.Reflection.AssemblyTitle("HOOD Mod Loader Setup")]'
   '[assembly: System.Reflection.AssemblyProduct("HOOD Mod Loader")]'
   ('[assembly: System.Reflection.AssemblyFileVersion("'+$fileVersion+'")]')
   ('[assembly: System.Reflection.AssemblyInformationalVersion("'+$Version+'")]')
   ('namespace HoodShell { internal static class ReleaseInfo { internal const string Version="'+$Version+'"; internal const string Hash="'+$hash+'"; internal static readonly bool ExternalRuntime='+$external+'; } }')
 ) -join [Environment]::NewLine
 [IO.File]::WriteAllText($identity,$source,[Text.UTF8Encoding]::new($false))
 try {
   $dest=Join-Path $out 'HOOD Mod Loader Setup.exe'
   $files=@($common,(Join-Path $PSScriptRoot 'Setup.cs'),(Join-Path $PSScriptRoot 'NativeSetup.cs'),(Join-Path $PSScriptRoot 'BackupForm.cs'),(Join-Path $PSScriptRoot 'VerifiedPayload.cs'),(Join-Path $PSScriptRoot 'RuntimeAcquisition.cs'),$identity)
   & $csc @flags ("/out:"+$dest) ("/resource:"+$zip+",HoodPayload") @files
   if($LASTEXITCODE -ne 0){throw 'One-file WinForms installer compilation failed.'}
 } finally { if([IO.File]::Exists($identity)){[IO.File]::Delete($identity)} }
Get-FileHash -Algorithm SHA256 -LiteralPath $dest
} finally {$payloadStream.Dispose()}

