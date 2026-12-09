@echo off
rem Run the repo-local .NET SDK (Windows twin of scripts/dotnet.sh) with caches under .tools\.
setlocal
set "HERE=%~dp0.."
set "TOOLS=%SCENELAB_TOOLS%"
if "%TOOLS%"=="" set "TOOLS=%HERE%\.tools"
if not exist "%TOOLS%\dotnet\dotnet.exe" (
  echo repo-local .NET SDK not found ^(expected .tools\dotnet\dotnet.exe^); see docs/dev_conventions.md 1>&2
  exit /b 127
)
set "DOTNET_ROOT=%TOOLS%\dotnet"
set "DOTNET_CLI_HOME=%TOOLS%\dotnet-home"
set "NUGET_PACKAGES=%TOOLS%\nuget"
set "DOTNET_CLI_TELEMETRY_OPTOUT=1"
set "DOTNET_NOLOGO=1"
set "DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1"
"%TOOLS%\dotnet\dotnet.exe" %*
exit /b %ERRORLEVEL%
