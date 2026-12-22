param([Parameter(Mandatory=$true)][string]$BuildDir,[switch]$Smoke)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $BuildDir).Path
$payload=Join-Path $root 'payload'
$version=(Get-Content -LiteralPath "$PSScriptRoot\VERSION" -Raw).Trim()
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$info=Join-Path $root 'AssemblyInfo.cs'
@"
using System.Reflection;
[assembly: AssemblyTitle("Calico Active Conversations")]
[assembly: AssemblyProduct("Calico Active Conversations")]
[assembly: AssemblyCompany("Calico Design Co.")]
[assembly: AssemblyVersion("$version.0")]
[assembly: AssemblyFileVersion("$version.0")]
"@ | Set-Content -LiteralPath $info -Encoding ascii
$argsList=@('/nologo','/target:winexe','/platform:x64','/optimize+','/codepage:65001',"/win32icon:$root\board.ico",
    '/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll','/r:System.Net.Http.dll','/r:System.Security.dll',
    "/r:$payload\Microsoft.Web.WebView2.Core.dll","/r:$payload\Microsoft.Web.WebView2.WinForms.dll")
if($Smoke){$argsList+=@('/define:SMOKE',"/out:$root\Smoke.exe","$PSScriptRoot\Smoke.cs")}
else{$argsList+="/out:$root\CalicoActiveConversations.exe"}
$argsList+=@($info,"$PSScriptRoot\Desktop.cs","$PSScriptRoot\Bridge.cs","$PSScriptRoot\Notes.cs")
& $csc @argsList
if($LASTEXITCODE){throw 'Desktop compilation failed.'}
