param(
    [Parameter(Mandatory)][string]$CliPath,
    [Parameter(Mandatory)][string]$ProjectFile,
    [Parameter(Mandatory)][string]$EvidenceDirectory
)

$ErrorActionPreference = 'Stop'
$CliPath = (Resolve-Path -LiteralPath $CliPath).Path
$ProjectFile = (Resolve-Path -LiteralPath $ProjectFile).Path.Replace('\','/')
New-Item -ItemType Directory -Path $EvidenceDirectory -Force | Out-Null
$EvidenceDirectory = (Resolve-Path -LiteralPath $EvidenceDirectory).Path
$probeRoot = Join-Path $PSScriptRoot '../../artifacts/cli-probe'
$identity = Get-Content -LiteralPath (Join-Path $probeRoot 'identity.json') -Raw | ConvertFrom-Json
$script:ProbeCommandNumber = 0

function Invoke-ProbeCli {
    param([string]$Name, [string[]]$CliArguments)
    $script:ProbeCommandNumber++
    $raw = (& $CliPath @CliArguments | Out-String)
    $processExitCode = $LASTEXITCODE
    $raw | Set-Content -LiteralPath (Join-Path $EvidenceDirectory ($Name + '.json')) -Encoding utf8
    @{ arguments = $CliArguments; exitCode = $processExitCode; recordedAt = [DateTimeOffset]::UtcNow.ToString('o') } |
        ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $EvidenceDirectory ($Name + '-command.json')) -Encoding utf8
    $response = $raw | ConvertFrom-Json
    if ($processExitCode -ne 0 -or -not $response.ok) { throw ('CLI failed: ' + $Name + ' / ' + ($response.error | ConvertTo-Json -Depth 10 -Compress)) }
    return $response
}

$doctor = Invoke-ProbeCli 'doctor' @('doctor')
if (-not $doctor.value.connected -or -not $doctor.value.versionMatch) { throw 'Editor bridge is disconnected or its version differs from the CLI.' }
$pcbSource = Join-Path (Split-Path -Parent $ProjectFile) ('pcb/' + $identity.pcbName + '.epcb2')
$format = Invoke-ProbeCli 'format-pcb' @('format','validate','--file',$pcbSource.Replace('\','/'),'--max-problems','10')
if (-not $format.value.ok) { throw 'Strict PCB file-format validation failed; inspect format-pcb.json.' }
$sessionId = $null
try {
    $opened = Invoke-ProbeCli 'open' @('open','--path',$ProjectFile,'--headless','true')
    $sessionId = $opened.value.sessionId
    if (-not $sessionId) { throw 'CLI did not return a session ID.' }
    $probeArguments = @{pageId=$identity.pageId;pcbId=$identity.pcbId;projectPath=$ProjectFile} | ConvertTo-Json -Compress
    # The API returns false immediately if the editor message topic is not
    # registered yet. Poll readiness without repeating any write operation.
    $readinessDeadline = [DateTimeOffset]::UtcNow.AddSeconds(45)
    $readinessAttempt = 0
    do {
        $readinessAttempt++
        $ready = Invoke-ProbeCli ('ready-' + $readinessAttempt) @('invoke','--session',$sessionId,'--ext-uuid','eda','--args',$probeArguments,'--code','return await eda.dmt_Project.waitForReady(__CLI__.args.projectPath,5000);')
        if ($ready.value -eq $true) { break }
        if ([DateTimeOffset]::UtcNow -gt $readinessDeadline) { throw 'Project did not become ready within the startup budget.' }
        Start-Sleep -Milliseconds 300
    } while ($true)
    $result = Invoke-ProbeCli 'readback' @('invoke','--session',$sessionId,'--ext-uuid','eda','--code-file',(Join-Path $PSScriptRoot 'reopen-verify.js').Replace('\','/'),'--args',$probeArguments,'--timeout','90000')
    if ($result.value.pcbDrc.state -ne 'passed') { throw 'PCB DRC did not pass.' }
    $result.value | ConvertTo-Json -Depth 15
}
finally {
    if ($sessionId) { Invoke-ProbeCli 'close' @('session','close','--session',$sessionId,'--destroy','true') | Out-Null }
}
