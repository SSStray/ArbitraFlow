[CmdletBinding()]
param(
    [ValidateSet("start","stop","stop-assistant","status")][string]$Action = "start",
    [string]$IdeaHome,
    [string]$JavaHome = $env:JAVA_HOME,
    [string]$MavenHome = $env:MAVEN_HOME,
    [switch]$WithAssistant,
    [switch]$Build
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath "$PSScriptRoot/..").Path
$server = "$root/server"
$jar = "target/review-0.1.0.jar"
$url = "http://127.0.0.1:18081/"
$patterns = @{
    api = ' -jar target/review-0\.1\.0\.jar\s*$'
    worker = ' -jar target/review-0\.1\.0\.jar worker 18081\s*$'
    assistant = ' -m uvicorn app\.assist:app --host 127\.0\.0\.1 --port 18082\s*$'
}

function Save-ReviewProcess([string]$name, [int]$number) {
    $process = Get-Process -Id $number
    "$number $($process.StartTime.ToUniversalTime().Ticks)" |
        Set-Content -LiteralPath "$server/target/$name.pid" -Encoding ascii
    Write-Host "$name started, PID $number"
}

function Get-ReviewProcess([string]$name) {
    $file = "$server/target/$name.pid"
    if (!(Test-Path -LiteralPath "$file")) { return }
    $number, $ticks = (Get-Content -LiteralPath "$file" -TotalCount 1).Split(" ")
    $process = Get-Process -Id ([int]$number) -ErrorAction SilentlyContinue
    if (!$process -or $process.StartTime.ToUniversalTime().Ticks -ne [long]$ticks) { return }
    $info = Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$number)"
    if ($info.CommandLine -match $patterns[$name]) { return $process }
}

function Test-ReviewPort([int]$port) {
    $network = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties()
    return $network.GetActiveTcpListeners().Port -contains $port
}

if ($Action -ne "start") {
    foreach ($name in @("worker","assistant","api")) {
        if ($Action -eq "stop-assistant" -and $name -ne "assistant") { continue }
        $process = Get-ReviewProcess $name
        if (!$process) { Write-Host "$name not managed or stopped"; continue }
        if ($Action -in @("stop","stop-assistant")) {
            Stop-Process -InputObject $process
            [void]$process.WaitForExit(5000)
            Write-Host "$name stopped"
        } else { Write-Host "$name running, PID $($process.Id)" }
    }
    return
}

if ($IdeaHome) {
    $JavaHome = "$IdeaHome/jbr"
    $MavenHome = "$IdeaHome/plugins/maven/lib/maven3"
}
$java = if ($JavaHome) { "$JavaHome/bin/java.exe" } else { (Get-Command java.exe).Source }
$running = Get-ReviewProcess "api"
if (!$running -and (Test-ReviewPort 18081)) { throw "Port 18081 already in use. Existing process left untouched." }
if ($Build -and ($running -or (Get-ReviewProcess "worker"))) { throw "Stop this demo before rebuilding." }

if ($Build -or !(Test-Path -LiteralPath "$root/workbench/dist/index.html")) {
    Push-Location -LiteralPath "$root/workbench"
    try {
        if (!(Test-Path -LiteralPath "node_modules/.bin/vite.cmd")) {
            & npm.cmd install --ignore-scripts --no-audit --no-fund
            if ($LASTEXITCODE) { throw "npm install failed" }
        }
        & npm.cmd run build
        if ($LASTEXITCODE) { throw "Workbench build failed" }
    } finally { Pop-Location }
}
if ($Build -or !(Test-Path -LiteralPath "$server/$jar")) {
    Push-Location -LiteralPath "$server"
    try {
        if ($MavenHome) {
            $options = @("-Dmaven.multiModuleProjectDirectory=$server", "-Dmaven.home=$MavenHome",
                "-Dclassworlds.conf=$MavenHome/bin/m2.conf", "-cp", "$MavenHome/boot/*",
                "org.codehaus.plexus.classworlds.launcher.Launcher", "-B", "-ntp", "package")
            & "$java" @options
        } else { & mvn.cmd -B -ntp package }
        if ($LASTEXITCODE) { throw "Maven build failed. Use JDK 21 and Maven 3.9." }
    } finally { Pop-Location }
}

function Start-ReviewService([string]$name, [string]$program, [string]$arguments, [string]$directory) {
    $options = @{
        FilePath = $program
        WorkingDirectory = $directory
        ArgumentList = $arguments
        RedirectStandardOutput = "$server/target/$name.log"
        RedirectStandardError = "$server/target/$name-err.log"
    }
    $process = Start-Process -WindowStyle Hidden @options -PassThru
    if ($name -ne "assistant") { Save-ReviewProcess $name $process.Id }
    return $process
}

if (!$running) { $running = Start-ReviewService "api" "$java" "-jar $jar" "$server" }
for ($i=0; $i -lt 100 -and !$running.HasExited -and !(Test-ReviewPort 18081); $i++) {
    Start-Sleep -Milliseconds 300
}
if ($running.HasExited -or !(Test-ReviewPort 18081)) {
    throw "API unavailable. Check JDK 21, server/target/api.log and api-err.log."
}
$response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10
if ($response.Content -notmatch "ArbitraFlow") { throw "Unexpected service on port 18081" }
if (!(Get-ReviewProcess "worker")) {
    $worker = Start-ReviewService "worker" "$java" "-jar $jar worker 18081" "$server"
}
Write-Host "Workbench: $url"

if ($WithAssistant -and !(Get-ReviewProcess "assistant")) {
    if (Test-ReviewPort 18082) { throw "Port 18082 in use. Existing process left untouched." }
    $uv = (Get-Command uv.exe).Source
    $arguments = 'run --no-project --with "fastapi>=0.115,<1" --with "uvicorn>=0.34" --with "pydantic>=2.10,<3" python -m uvicorn app.assist:app --host 127.0.0.1 --port 18082'
    $model = "$root/backend/.data/Qwen3-0.6B-Q8_0.gguf"
    if ((Test-Path -LiteralPath "$model") -and (Get-FileHash -LiteralPath "$model").Hash -eq "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031") {
        $arguments = $arguments.Replace('run --no-project', 'run --no-project --python 3.13 --with "https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.19/llama_cpp_python-0.3.19-cp313-cp313-win_amd64.whl#sha256=a7ff33fd7f76f4d747f13e032c66747c3c8b05b4ea185609c6b133032ec7249a"')
    } else {
        Write-Warning "Qwen not installed or hash mismatch. Evidence grouping and the pinned ranker are still available."
    }
    $runner = Start-ReviewService "assistant" "$uv" $arguments "$root/backend"
    for ($i=0; $i -lt 150 -and !$runner.HasExited -and !(Test-ReviewPort 18082); $i++) {
        Start-Sleep -Milliseconds 300
    }
    $child = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($runner.Id)" |
        Where-Object { $_.CommandLine -match $patterns.assistant } | Select-Object -First 1
    if ($child) {
        # A Windows venv may use a launcher in front of the actual interpreter.
        $interpreter = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($child.ProcessId)" |
            Where-Object { $_.CommandLine -match $patterns.assistant } | Select-Object -First 1
        if ($interpreter) { $child = $interpreter }
        Save-ReviewProcess "assistant" $child.ProcessId
    }
    if (!$child -or !(Test-ReviewPort 18082)) {
        Write-Warning "Assistant unavailable. See server/target/assistant-err.log. Manual review is available."
    }
}
