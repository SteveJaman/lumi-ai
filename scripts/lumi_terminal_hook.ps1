# Lumi: let her react when a command fails in this PowerShell.
#
# Dot-sourced from your PowerShell profile (scripts/install_terminal_hook.py adds
# or removes the line). After a command fails it posts the exit code and the
# program's bare name to Lumi's local Event API (127.0.0.1:5057/terminal),
# never the rest of the command line, and only when the command failed, or
# when the program that last failed then succeeds (so she can cheer).
# Successes of anything else are never sent.
# Fire and forget: the prompt never waits for Lumi, and nothing happens if
# she isn't running. Ctrl+C isn't a failure.
#
# It wraps your prompt. VS Code's shell integration wraps the prompt again
# after the profile loads; the hook notices and puts itself back on the
# outside (from the second prompt on), so it still sees whether the last
# command failed, and VS Code still gets the real result too.

if ($global:__LumiHook) { return }

$global:__LumiHook = @{
    Original = if (Test-Path function:global:prompt) { ${function:global:prompt} } else {
        { "PS $($executionContext.SessionState.Path.CurrentLocation)$('>' * ($nestedPromptLevel + 1)) " } }
    Inner    = $null
    Depth    = 0
    LastId   = 0
    Failed   = ''          # the program that last failed, until it succeeds
    Url      = 'http://127.0.0.1:5057/terminal'
}
$global:__LumiHook.Inner = $global:__LumiHook.Original
$global:__LumiHook.LastId = [int](Get-History -Count 1 | ForEach-Object Id)

function global:__LumiProgram($line) {
    # The program: the first command in the line, by name only.
    $name = ''
    try {
        $tok = [System.Management.Automation.PSParser]::Tokenize($line, [ref]$null) |
            Where-Object Type -eq 'Command' | Select-Object -First 1
        if ($tok) { $name = [string]$tok.Content }
    } catch {}
    $name
}

function global:__LumiSend($body) {
    try {
        $wc = New-Object System.Net.WebClient
        $wc.Headers['Content-Type'] = 'application/json'
        $null = $wc.UploadStringTaskAsync($global:__LumiHook.Url, $body)
    } catch {}
}

function global:__LumiReport($line, $code, $ok) {
    $name = __LumiProgram $line
    $hook = $global:__LumiHook
    if ($ok) {
        # Only the program that last failed, succeeding now.
        $name = if ($name) { [System.IO.Path]::GetFileName($name) } else { '' }
        if ($name -and $hook.Failed -eq $name) {
            $hook.Failed = ''
            __LumiSend (@{ ok = $true; program = $name } | ConvertTo-Json -Compress)
        }
        return
    }
    $exit = $null
    if ($name) {
        $cmd = Get-Command $name -ErrorAction Ignore | Select-Object -First 1
        if ($cmd -and $cmd.CommandType -eq 'Application') { $exit = $code }
        $name = [System.IO.Path]::GetFileName($name)
    }
    $hook.Failed = $name
    __LumiSend (@{ exit = $exit; program = $name } | ConvertTo-Json -Compress)
}

function global:__LumiPrompt {
    $ok = $global:?
    $code = $global:LASTEXITCODE
    $hook = $global:__LumiHook

    if ($hook.Depth -gt 0) {
        # Called from inside a wrapper (VS Code's) that we sit outside of: be the old prompt.
        $global:LASTEXITCODE = $code
        if (-not $ok) { Write-Error 'lumi' -ErrorAction Ignore }
        return & $hook.Original
    }

    $mine = ${function:global:__LumiPrompt}
    $front = ${function:global:prompt}
    if ($front -and $front.ToString() -ne $mine.ToString()) {
        $hook.Inner = $front                       # someone wrapped us: go back outside
        Set-Item function:global:prompt $mine
    }

    try {
        $h = Get-History -Count 1
        if ($h -and $h.Id -ne $hook.LastId) {
            $hook.LastId = $h.Id
            if ("$($h.ExecutionStatus)" -ne 'Stopped' -and ($hook.Failed -or -not $ok)) {
                __LumiReport $h.CommandLine $code $ok
            }
        }
    } catch {}

    $hook.Depth++
    try {
        $global:LASTEXITCODE = $code
        if (-not $ok) { Write-Error 'lumi' -ErrorAction Ignore }   # hand the real result on
        & $hook.Inner
    } finally {
        $hook.Depth--
    }
}

Set-Item function:global:prompt ${function:global:__LumiPrompt}
