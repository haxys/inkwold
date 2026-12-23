# Installs Inkwold for whoever runs it, or brings it up to date. It needs no administrator.
#   powershell -ExecutionPolicy ByPass -c "irm @LATEST@/install.ps1 | iex"
# Worlds and saves are never touched. To take it off again: uv tool uninstall inkwold
& {
    $ErrorActionPreference = 'Stop'
    $from = '@FROM@'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    function Find-Uv {
        $found = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($found) { return $found.Source }
        $usual = Join-Path $HOME '.local\bin\uv.exe'
        if (Test-Path $usual) { return $usual }
    }

    $uv = Find-Uv
    if (-not $uv) {
        Write-Host 'Inkwold needs uv, which looks after Python for it. Installing uv first.'
        try { Invoke-RestMethod 'https://astral.sh/uv/@UV@/install.ps1' | Invoke-Expression } catch { Write-Host $_ }
        $uv = Find-Uv
        if (-not $uv) { throw 'uv could not be installed. See https://docs.astral.sh/uv, then run this again.' }
    }

    # Windows won't replace a program that is running, and would leave half of it behind.
    $place = Join-Path ("$(& $uv tool dir)" -replace '/', '\') 'inkwold\'
    $open = Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($place, 'OrdinalIgnoreCase') }
    if ($open) {
        Write-Host 'A world is open. Stop it with Ctrl+C where it is running, then run this again.'
        throw 'Nothing was changed.'
    }

    Write-Host 'Installing Inkwold @VERSION@...'
    # What uv reports as it goes comes on the error stream, which is not a failure.
    $ErrorActionPreference = 'Continue'
    & $uv tool install --quiet --force --no-config --python 3.15 --constraints "$from/constraints.txt" "inkwold @ $from/@WHEEL@"
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'What went wrong is above. If uv is old, try: uv self update'
        throw 'Inkwold was not installed.'
    }
    $bin = "$(& $uv tool dir --bin)" -replace '/', '\'
    $ready = ($env:PATH -split ';').TrimEnd('\') -contains $bin.TrimEnd('\')
    if (-not $ready) { & $uv tool update-shell --quiet }

    Write-Host ''
    Write-Host 'Inkwold @VERSION@ is installed.'
    if (-not $ready) { Write-Host 'Open a new terminal first, so that it can find the command.' }
    Write-Host 'Play an example:   inkwold serve cairnhold'
    Write-Host 'Make your own:     inkwold init "My World"'
}
