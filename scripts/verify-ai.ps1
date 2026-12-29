[CmdletBinding()]
param(
    [string]$IdeaHome,
    [switch]$WithModel,
    [switch]$Offline,
    [string]$Feedback
)

# Build and replay isolated fixtures. No running service or business database needed.
$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath "$PSScriptRoot/..").Path
$run = "verify-" + [guid]::NewGuid().ToString("N").Substring(0,12)
$folder = "$root/backend/.data/$run"
$fixture = "$root/server/target/$run.json"
$feedbackPath = if ($Feedback) { (Resolve-Path -LiteralPath "$Feedback").Path } else { "$root/docs/experiments/v4/practice-feedback.json" }
$mavenArgs = @("-B","-ntp","test","-Daf.fixtures=$run")
$python = @("run","--no-project","--python","3.13","--with","fastapi>=0.115,<1","--with","uvicorn>=0.34",
    "--with","pydantic>=2.10,<3","--with","pytest>=8","--with","httpx>=0.28,<1")
if ($Offline) {
    $mavenArgs += "-o"
    $python += "--offline"
}
if ($WithModel) {
    $runner = Get-Content -LiteralPath "$root/scripts/review.ps1" -Raw
    $wheel = [regex]::Match($runner,'https://github.com/abetlen/[^"]+whl#sha256=[a-z0-9]+').Value
    $model = "$root/backend/.data/Qwen3-0.6B-Q8_0.gguf"
    if (!$wheel -or !(Test-Path -LiteralPath "$model") -or
        (Get-FileHash -LiteralPath "$model").Hash -ne "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031") {
        throw "Expected the pinned local Qwen model. Omit -WithModel to verify without Qwen."
    }
    $python += @("--with",$wheel)
}
$python += @("python","-X","utf8","-m")

function Invoke-ArbitraCheck([string[]]$Parameters) {
    & uv.exe @python @Parameters
    if ($LASTEXITCODE) { throw "Verification failed: $($Parameters[0])" }
}

Write-Host "Run directory: $folder"
Push-Location -LiteralPath "$root/server"
try {
    if ($IdeaHome) {
        $maven = "$IdeaHome/plugins/maven/lib/maven3"
        & "$IdeaHome/jbr/bin/java.exe" "-Dmaven.multiModuleProjectDirectory=$root/server" "-Dmaven.home=$maven" "-Dclassworlds.conf=$maven/bin/m2.conf" "-cp" "$maven/boot/*" "org.codehaus.plexus.classworlds.launcher.Launcher" @mavenArgs
    } else {
        & mvn.cmd @mavenArgs
    }
    if ($LASTEXITCODE -or !(Test-Path -LiteralPath "$fixture")) { throw "JDK 21 and Maven 3.9 required." }
} finally { Pop-Location }

Push-Location -LiteralPath "$root/workbench"
try {
    & npm.cmd run build
    if ($LASTEXITCODE) { throw "Install local frontend dependencies before verification." }
} finally { Pop-Location }

Push-Location -LiteralPath "$root/backend"
try {
    Invoke-ArbitraCheck @("pytest","-q")
    Invoke-ArbitraCheck @("evals.rsi","--out","$folder/selection")
    Invoke-ArbitraCheck @("evals.rsi","--feedback","$feedbackPath","--out","$folder/feedback")
    Invoke-ArbitraCheck @("evals.workflow","--fixtures","$fixture","--out","$folder/workflow")
    $options = @("evals.benchmark","--policy","app/priority.json","--out","$folder/paired")
    if ($WithModel) { $options += "--qwen" }
    Invoke-ArbitraCheck $options
    $paired = Get-Content -LiteralPath "$folder/paired/benchmark.json" -Raw -Encoding utf8 | ConvertFrom-Json
    if ($paired.release_blockers.Count) { throw "Paired ranking gate failed." }
    if ($WithModel) {
        Invoke-ArbitraCheck @("evals.route_audit","--fixtures","$fixture","--out","$folder/navigation")
        $navigation = Get-Content -LiteralPath "$folder/navigation/routes.json" -Raw -Encoding utf8 | ConvertFrom-Json
        if (!$navigation.automatic_navigation) { throw "Source routing gate failed." }
    }
} finally { Pop-Location }
Write-Host "Independent replay finished: $folder"
Write-Host "No model was published. Repeated runs are regression checks, not new independent evidence."
