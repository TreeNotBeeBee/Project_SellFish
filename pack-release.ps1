param(
    [string]$OutputDirectory = (Join-Path $PSScriptRoot 'dist'),
    [string]$DotnetPath = 'dotnet',
    [string]$PackagesPath = '',
    [string]$ArtifactsPath = (Join-Path $PSScriptRoot 'artifacts')
)
$ErrorActionPreference = 'Stop'
$releaseDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$projectFile = [xml](Get-Content -LiteralPath (Join-Path $PSScriptRoot 'WindowPilot.csproj') -Raw)
$version = $projectFile.SelectSingleNode('/Project/PropertyGroup/Version').InnerText
$publishedApp = Join-Path $PSScriptRoot 'dist/WindowPilot-win-x64'

# 两个包来自同一份源码。运行库只进入便携包，源码包可按 global.json 重新构建。
& (Join-Path $PSScriptRoot 'build.ps1') -DotnetPath $DotnetPath -PackagesPath $PackagesPath -ArtifactsPath $ArtifactsPath -OutputPath $publishedApp
& (Join-Path $PSScriptRoot 'pack.ps1') -PublishPath $publishedApp -ArchivePath (Join-Path $releaseDirectory "sell-fish-$version-portable-win-x64.zip")
& (Join-Path $PSScriptRoot 'pack-source.ps1') -ArchivePath (Join-Path $releaseDirectory "sell-fish-$version-source.zip")
