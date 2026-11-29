# Windows side of spot: controls the Spotify app through Windows media controls.
# Started by spot.smtc, natively or from WSL. Runs on Windows PowerShell 5.1,
# which every Windows has. Keep this file ASCII: 5.1 reads it without a BOM.
#
# Protocol: one JSON object per line on stdin {"id":1,"cmd":"state"}, one per
# line on stdout {"id":1,"ok":true,...}. When stdin closes, spot is gone: pause,
# and close Spotify if spot had started it.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$utf8 = New-Object Text.UTF8Encoding $false
$in = New-Object IO.StreamReader ([Console]::OpenStandardInput()), $utf8
$out = New-Object IO.StreamWriter ([Console]::OpenStandardOutput()), $utf8
$out.AutoFlush = $true
$out.NewLine = "`n"

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1

function Await($op, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    if (-not $task.Wait(4000)) { throw 'Windows media controls did not answer' }
    $task.Result
}

$ns = 'Windows.Media.Control.GlobalSystemMediaTransportControlsSession'
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$null = [Windows.Media.MediaPlaybackAutoRepeatMode, Windows.Media, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType = WindowsRuntime]
$managerType = "${ns}Manager" -as [type]
$propsType = "${ns}MediaProperties" -as [type]
$script:manager = $null
$script:owned = $false

function Session {
    if (-not $script:manager) { $script:manager = Await ($managerType::RequestAsync()) $managerType }
    @($script:manager.GetSessions()) | Where-Object { $_.SourceAppUserModelId -match '^(SpotifyAB\.SpotifyMusic_|Spotify(\.exe)?$)' } |
        Select-Object -First 1
}

function Running { [bool](Get-Process -Name Spotify -ErrorAction SilentlyContinue) }

# Desktop install, then Microsoft Store install (its alias can be turned off)
function SpotifyExe {
    $paths = @("$env:APPDATA\Spotify\Spotify.exe", "$env:LOCALAPPDATA\Microsoft\WindowsApps\Spotify.exe")
    foreach ($p in $paths) {
        # Test-Path follows Store aliases into a folder it may not read
        if (Get-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue) { return $p }
    }
    if (Get-AppxPackage -Name SpotifyAB.SpotifyMusic -ErrorAction SilentlyContinue) { return 'spotify:' }
    $null
}

function ConfigFile { Join-Path $env:APPDATA 'spot\config.toml' }

function SharedId {
    $f = ConfigFile
    if ((Test-Path -LiteralPath $f) -and ((Get-Content -LiteralPath $f -Raw) -match '(?m)^\s*client_id\s*=\s*"([0-9a-f]{32})"')) {
        return $Matches[1]
    }
    ''
}

function Check($result, $what) { if (-not $result) { throw "Spotify refused: $what" } }

function Handle($r) {
    switch ($r.cmd) {
        'hello' {
            return @{ computer = $env:COMPUTERNAME; installed = [bool](SpotifyExe); running = (Running); clientId = (SharedId) }
        }
        'state' {
            $s = Session
            if (-not $s) { return @{ available = $false; running = (Running) } }
            $p = Await ($s.TryGetMediaPropertiesAsync()) $propsType
            $info = $s.GetPlaybackInfo()
            $t = $s.GetTimelineProperties()
            $pos = $t.Position.TotalSeconds
            $status = "$($info.PlaybackStatus)"
            if ($status -eq 'Playing' -and $t.LastUpdatedTime.Year -gt 2000) {
                $pos += [Math]::Max(0.0, ([DateTimeOffset]::UtcNow - $t.LastUpdatedTime).TotalSeconds)
            }
            return @{
                available = $true; running = $true; status = $status
                title = "$($p.Title)"; artist = "$($p.Artist)"; album = "$($p.AlbumTitle)"
                trackNumber = [int]$p.TrackNumber
                position = $pos; length = $t.EndTime.TotalSeconds
                shuffle = ($info.IsShuffleActive -eq $true); loop = "$($info.AutoRepeatMode)"
            }
        }
        'start' {
            if (Running) { return @{ started = $false } }
            $exe = SpotifyExe
            if (-not $exe) { throw 'Spotify is not installed' }
            $script:owned = $true
            if ($exe -eq 'spotify:') { Start-Process $exe } else { Start-Process -FilePath $exe -ArgumentList '--minimized' }
            return @{ started = $true }
        }
        'own' { $script:owned = $true; return @{} }      # the bridge was restarted: remember that spot started the app
        'playpause' { Check (Await ((Need).TryTogglePlayPauseAsync()) ([bool])) 'play/pause'; return @{} }
        'pause' { Check (Await ((Need).TryPauseAsync()) ([bool])) 'pause'; return @{} }
        'next' { Check (Await ((Need).TrySkipNextAsync()) ([bool])) 'next track'; return @{} }
        'previous' { Check (Await ((Need).TrySkipPreviousAsync()) ([bool])) 'previous track'; return @{} }
        'seek' {
            $ticks = [long]([double]$r.value * 10000000)
            Check (Await ((Need).TryChangePlaybackPositionAsync($ticks)) ([bool])) 'seek'; return @{}
        }
        'shuffle' { Check (Await ((Need).TryChangeShuffleActiveAsync([bool]$r.value)) ([bool])) 'shuffle'; return @{} }
        'loop' {
            $mode = [Windows.Media.MediaPlaybackAutoRepeatMode]$(if ($r.value -eq 'Playlist') { 'List' } else { $r.value })
            Check (Await ((Need).TryChangeAutoRepeatModeAsync($mode)) ([bool])) 'repeat'; return @{}
        }
        'thumbnail' {
            $s = Session
            if (-not $s) { return @{ data = '' } }
            $p = Await ($s.TryGetMediaPropertiesAsync()) $propsType
            if (-not $p.Thumbnail) { return @{ data = '' } }
            $stream = Await ($p.Thumbnail.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
            # PowerShell cannot cast the WinRT object itself: go through reflection
            $read = [System.IO.WindowsRuntimeStreamExtensions].GetMethods() | Where-Object {
                $_.Name -eq 'AsStreamForRead' -and $_.GetParameters().Count -eq 1 } | Select-Object -First 1
            $net = $read.Invoke($null, @($stream))
            $mem = New-Object IO.MemoryStream
            $net.CopyTo($mem); $net.Dispose()
            return @{ data = [Convert]::ToBase64String($mem.ToArray()) }
        }
        'share' {
            $f = ConfigFile
            if (-not (Test-Path -LiteralPath $f) -and $r.value -match '^[0-9a-f]{32}$') {
                $null = New-Item -ItemType Directory -Force -Path (Split-Path $f)
                [IO.File]::WriteAllText($f, "client_id = `"$($r.value)`"`n", $utf8)
            }
            return @{}
        }
        'release' {                                       # normal quit
            Stop-Music
            return @{}
        }
        'detach' { return @{} }                           # leave without touching the music
        default { throw "Unknown command $($r.cmd)" }
    }
}

function Need {
    $s = Session
    if (-not $s) { throw 'Spotify is not ready yet' }
    $s
}

function Stop-Music {
    try {
        $s = Session
        if ($s -and "$($s.GetPlaybackInfo().PlaybackStatus)" -eq 'Playing') { $null = Await ($s.TryPauseAsync()) ([bool]) }
    } catch {}
    if ($script:owned) {
        $script:owned = $false
        Get-Process -Name Spotify -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    }
}

$released = $false
try {
    while ($null -ne ($line = $in.ReadLine())) {
        if (-not $line.Trim()) { continue }
        $id = 0
        try {
            $r = $line | ConvertFrom-Json
            $id = $r.id
            $reply = Handle $r
            $reply.ok = $true
            if ($r.cmd -in 'release', 'detach') { $released = $true }
        } catch {
            $e = $_.Exception
            while ($e.InnerException) { $e = $e.InnerException }
            $reply = @{ ok = $false; error = $e.Message }
            $script:manager = $null                       # ask Windows again next time
        }
        $reply.id = $id
        $out.WriteLine(($reply | ConvertTo-Json -Compress))
        if ($released) { break }
    }
} finally {
    if (-not $released) { Stop-Music }
}
