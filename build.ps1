# Windows x64 build. An ordinary source build never opens the maintainer's signing key.
[CmdletBinding()]
param([string]$Compiler = 'makensis.exe',
      [string]$RuntimeZip = '',
      [string]$Destination = '',
      [switch]$SignRelease)
$ErrorActionPreference='Stop'
$version=(Get-Content -LiteralPath "$PSScriptRoot\VERSION" -Raw).Trim()
if($version -notmatch '^\d{1,5}\.\d{1,5}\.\d{1,5}$'){throw 'Expected VERSION in major.minor.patch format.'}
if(-not $Destination){$Destination=Join-Path $PSScriptRoot "dist\$version"}
$dest=[IO.Path]::GetFullPath($Destination)
if($dest -eq $PSScriptRoot){throw 'Use a separate output folder.'}
[void][IO.Directory]::CreateDirectory($dest)
$compilerPath=(Get-Command $Compiler -ErrorAction Stop).Source
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if(-not $RuntimeZip){
    $RuntimeZip=Join-Path $dest 'python.zip'
    if(-not (Test-Path -LiteralPath $RuntimeZip)){
        Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip' -OutFile $RuntimeZip
    }
}
if((Get-FileHash -LiteralPath $RuntimeZip -Algorithm SHA256).Hash -ne '52B9775FE08EB7344068FB2EA161482CD78FDCCBBE921603271CD60AAAEC5964'){throw 'Wrong Python runtime hash.'}
$payload=Join-Path $dest 'payload'
Add-Type -AssemblyName System.IO.Compression.FileSystem
if(Test-Path -LiteralPath $payload){throw 'Use a fresh destination directory for each build.'}
[IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path -LiteralPath $RuntimeZip).Path,$payload)
$names=@(Get-ChildItem -LiteralPath $payload -File | Select-Object -ExpandProperty Name)
$names+=@('board.ico','VerifyRelease.exe','board.py','updates.py','board.js','index.html','style.css','mark.svg','VERSION','README.md','NOTICE.txt')
$names | ForEach-Object {'Delete "$INSTDIR\$1\'+$_+'"'} | Set-Content -LiteralPath "$dest\owned-files.nsh" -Encoding ascii
Push-Location -LiteralPath $dest
try {
    & $csc /nologo /target:exe /optimize+ /r:System.Drawing.dll /out:Brand.exe "$PSScriptRoot\Brand.cs"
    if ($LASTEXITCODE) {throw 'Cannot build branding tool'}
    & '.\Brand.exe'
    if($LASTEXITCODE){throw 'Cannot create installer artwork'}
    & $csc /nologo /target:exe /optimize+ /out:VerifyRelease.exe "/resource:$PSScriptRoot\release.xml,release.xml" "$PSScriptRoot\ReleaseKey.cs"
    if ($LASTEXITCODE){throw 'Cannot build signature verifier'}
    & $compilerPath /V2 "/DOUT=$dest" "/DVER=$version" "$PSScriptRoot\setup.nsi"
    if ($LASTEXITCODE){throw 'Installer compilation failed'}
    $asset='CalicoActiveConversations-Setup.exe'
    $hash=(Get-FileHash -LiteralPath $asset).Hash.ToLowerInvariant()
    ($hash+'  '+$asset) | Set-Content -LiteralPath "$asset.sha256" -Encoding ascii
    if ($SignRelease){
        & $csc /nologo /target:exe /optimize+ /define:SIGNER /out:SignRelease.exe "$PSScriptRoot\ReleaseKey.cs"
        if($LASTEXITCODE){throw 'Cannot build release signer'}
        & '.\SignRelease.exe' sign "$PSScriptRoot\release.xml" $version $asset "$asset.sig"
        if($LASTEXITCODE){throw 'Release signature failed'}
        & '.\VerifyRelease.exe' $version $asset "$asset.sig"
        if($LASTEXITCODE){throw 'Signature verification failed'}
    }
    Write-Output "Built $version in $dest"
    Write-Output $hash
} finally {Pop-Location}
