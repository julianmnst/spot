# Install or update spot on Windows. No admin rights, nothing to prepare:
#   irm https://raw.githubusercontent.com/julianmnst/spot/master/install.ps1 | iex
# $env:SPOT_REF = 'branch' installs another branch, $env:SPOT_NO_LAUNCH = 1 does not start spot.
& {
    $ErrorActionPreference = 'Stop'
    $ref = if ($env:SPOT_REF) { $env:SPOT_REF } else { 'master' }
    $source = if ($env:SPOT_SOURCE) { $env:SPOT_SOURCE } else { "https://github.com/julianmnst/spot/archive/$ref.zip" }

    # uv installs spot apart from everything else, and brings Python if there is none
    $bin = Join-Path $env:USERPROFILE '.local\bin'
    $env:Path = "$bin;$env:Path"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host 'Getting uv (installs Python programs)' -ForegroundColor White
        $tmp = Join-Path ([IO.Path]::GetTempPath()) "uv-install-$PID.ps1"
        Invoke-WebRequest -UseBasicParsing https://astral.sh/uv/install.ps1 -OutFile $tmp
        $env:UV_INSTALL_DIR = $bin
        $env:UV_NO_MODIFY_PATH = '1'
        # its own process: it may stop with exit, and that would close this window
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $tmp | Out-Null
        $failed = $LASTEXITCODE -ne 0
        Remove-Item $tmp -ErrorAction SilentlyContinue
        if ($failed -or -not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Write-Host 'spot could not be installed: uv did not install.' -ForegroundColor Red
            return
        }
    }

    Write-Host 'Installing spot' -ForegroundColor White
    # uv writes progress to stderr, which is not an error
    $ErrorActionPreference = 'Continue'
    & uv tool install --quiet --force --reinstall --python '>=3.12' "spot @ $source"
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'spot could not be installed: see the message above. If spot is open, close it and try again.' -ForegroundColor Red
        return
    }
    $bin = (& uv tool dir --bin).Trim()
    if (-not $env:SPOT_NO_PATH) { & uv tool update-shell --quiet 2>$null }
    $env:Path = "$bin;$env:Path"
    Write-Host "Done. $(& "$bin\spot.exe" --version)" -ForegroundColor White

    if ($env:SPOT_NO_LAUNCH -or [Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
        Write-Host 'Run: spot'
    } else {
        & "$bin\spot.exe"
    }
}
