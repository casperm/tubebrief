param(
    [Parameter(Mandatory=$true)][string]$WavPath,
    [Parameter(Mandatory=$true)][string]$OutputJson,
    [string]$Locale = "en-US",
    [int]$WindowSec = 45,
    [string]$ContextTerms = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Add-Type -AssemblyName System.Speech

function Format-Timestamp([double]$Seconds) {
    $secInt = [Math]::Max(0, [int][Math]::Floor($Seconds))
    $hrs = [int][Math]::Floor($secInt / 3600)
    $mins = [int][Math]::Floor(($secInt % 3600) / 60)
    $secs = [int]($secInt % 60)
    if ($hrs -gt 0) {
        return ("{0:D2}:{1:D2}:{2:D2}" -f $hrs, $mins, $secs)
    }
    return ("{0:D2}:{1:D2}" -f $mins, $secs)
}

try {
    $culture = New-Object System.Globalization.CultureInfo($Locale)
    $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($culture)
} catch {
    Write-Error "Failed to initialize Windows SpeechRecognitionEngine for locale '$Locale'. Ensure the Windows Speech language pack is installed, or use --backend faster-whisper / openai-whisper. Details: $_"
    exit 2
}

$dictation = New-Object System.Speech.Recognition.DictationGrammar
$dictation.Name = "DefaultDictation"
$engine.LoadGrammar($dictation)

if (-not [string]::IsNullOrWhiteSpace($ContextTerms)) {
    $terms = $ContextTerms.Split(",") | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" }
    if ($terms.Count -gt 0) {
        try {
            $choices = New-Object System.Speech.Recognition.Choices
            $choices.Add($terms)
            $gb = New-Object System.Speech.Recognition.GrammarBuilder($choices)
            $gb.Culture = $engine.RecognizerInfo.Culture
            $ctxGrammar = New-Object System.Speech.Recognition.Grammar($gb)
            $ctxGrammar.Name = "ContextualHints"
            $engine.LoadGrammar($ctxGrammar)
        } catch {
            # Ignore custom grammar errors and proceed with dictation grammar
        }
    }
}

$engine.SetInputToWaveFile($WavPath)

$rawPhrases = @()
$totalDuration = 0.0

while ($true) {
    $res = $engine.Recognize()
    if ($null -eq $res) {
        break
    }
    if (-not [string]::IsNullOrWhiteSpace($res.Text)) {
        $startSec = $res.Audio.AudioPosition.TotalSeconds
        $durSec = $res.Audio.Duration.TotalSeconds
        $endSec = $startSec + $durSec
        if ($endSec -gt $totalDuration) {
            $totalDuration = $endSec
        }
        $rawPhrases += [PSCustomObject]@{
            start = [Math]::Round($startSec, 2)
            end   = [Math]::Round($endSec, 2)
            text  = $res.Text.Trim()
        }
    }
}

$engine.Dispose()

# Group short utterances into ~WindowSec segments
$segments = @()
$curStart = -1.0
$curEnd = 0.0
$curTexts = @()
$segIdx = 1

foreach ($p in $rawPhrases) {
    if ($curStart -lt 0) {
        $curStart = $p.start
    }
    $curEnd = $p.end
    $curTexts += $p.text

    if (($curEnd - $curStart) -ge $WindowSec) {
        $joined = ($curTexts -join " ").Trim()
        $segments += [ordered]@{
            index           = $segIdx
            start           = [Math]::Round($curStart, 2)
            end             = [Math]::Round($curEnd, 2)
            start_formatted = Format-Timestamp $curStart
            end_formatted   = Format-Timestamp $curEnd
            text            = $joined
        }
        $segIdx++
        $curStart = -1.0
        $curTexts = @()
    }
}

if ($curTexts.Count -gt 0) {
    $joined = ($curTexts -join " ").Trim()
    $segments += [ordered]@{
        index           = $segIdx
        start           = [Math]::Round($curStart, 2)
        end             = [Math]::Round($curEnd, 2)
        start_formatted = Format-Timestamp $curStart
        end_formatted   = Format-Timestamp $curEnd
        text            = $joined
    }
}

$fullText = ($segments | ForEach-Object { $_.text }) -join " "

$payload = [ordered]@{
    locale             = $Locale
    backend            = "windows-sapi"
    audio_path         = $WavPath
    duration_seconds   = [Math]::Round($totalDuration, 2)
    duration_formatted = Format-Timestamp $totalDuration
    segment_count      = $segments.Count
    segments           = $segments
    full_text          = $fullText
}

$jsonStr = $payload | ConvertTo-Json -Depth 6
[System.IO.File]::WriteAllText($OutputJson, $jsonStr, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "[windows-sapi] Saved $($segments.Count) segments to $OutputJson"
