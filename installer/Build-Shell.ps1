[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$OutputDirectory,
 [Parameter(Mandatory=$true)][string]$PayloadZip,
 [ValidateSet('1.4.3','1.4.3-rc.4')][string]$Version='1.4.3-rc.4',
 [switch]$ExternalRuntime
)
$ErrorActionPreference='Stop'
if (($Version -eq '1.4.3') -ne $ExternalRuntime.IsPresent) {
 throw 'Version 1.4.3 requires the external-runtime payload. Bundled-runtime builds are private QA only.'
}
$zip=(Resolve-Path -LiteralPath $PayloadZip).ProviderPath
if($ExternalRuntime){
 Add-Type -AssemblyName System.IO.Compression.FileSystem
 $payload=[IO.Compression.ZipFile]::OpenRead($zip)
 try{
  $entries=@($payload.Entries | ForEach-Object FullName)
  if(@($entries | Where-Object { $_ -eq 'runtime/python314._pth' }).Count -ne 1 -or
     @($entries | Where-Object { ($_ -like 'runtime/*' -and $_ -ne 'runtime/python314._pth') -or
                         $_ -match '\.(exe|dll|pyd|zip|cat|pck)$' }).Count -ne 0){
   throw 'External-runtime payload unexpectedly contains a runtime binary or archive.'
  }
 }finally{$payload.Dispose()}
}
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

