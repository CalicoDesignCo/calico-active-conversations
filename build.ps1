# Windows x64 build. An ordinary source build never opens the maintainer's signing key.
[CmdletBinding()]
param([string]$Compiler = 'makensis.exe',
      [string]$RuntimeZip = '',
      [string]$WebViewZip = '',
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
if(-not $WebViewZip){
    $WebViewZip=Join-Path $dest 'webview.nupkg'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4402.50/microsoft.web.webview2.1.0.4402.50.nupkg' -OutFile $WebViewZip
}
if((Get-FileHash -LiteralPath $WebViewZip).Hash -ne 'CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B'){throw 'Wrong WebView2 SDK hash.'}
if(Test-Path -LiteralPath $payload){throw 'Use a fresh destination directory for each build.'}
[IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path -LiteralPath $RuntimeZip).Path,$payload)
$sdk=[IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $WebViewZip).Path)
try {
    foreach($item in @('lib/net462/Microsoft.Web.WebView2.Core.dll','lib/net462/Microsoft.Web.WebView2.WinForms.dll','runtimes/win-x64/native/WebView2Loader.dll','NOTICE.txt','LICENSE.txt')){
        $name=Split-Path $item -Leaf
        if($name.EndsWith('.txt')){$name='WebView2-'+$name}
        [IO.Compression.ZipFileExtensions]::ExtractToFile($sdk.GetEntry($item),(Join-Path $payload $name))
    }
}finally{$sdk.Dispose()}
$names=@(Get-ChildItem -LiteralPath $payload -File | Select-Object -ExpandProperty Name)
$names+=@('board.ico','CalicoActiveConversations.exe','VerifyRelease.exe','board.py','updates.py','board.js','notepad.js','index.html','style.css','mark.svg','VERSION','README.md','NOTICE.txt')
$names | ForEach-Object {'Delete "$INSTDIR\$1\'+$_+'"'} | Set-Content -LiteralPath "$dest\owned-files.nsh" -Encoding ascii
Push-Location -LiteralPath $dest
try {
    & $csc /nologo /target:exe /optimize+ /r:System.Drawing.dll /out:Brand.exe "$PSScriptRoot\Brand.cs"
    if ($LASTEXITCODE) {throw 'Cannot build branding tool'}
    & '.\Brand.exe'
    if($LASTEXITCODE){throw 'Cannot create installer artwork'}
    & "$PSScriptRoot\compile.ps1" -BuildDir $dest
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
