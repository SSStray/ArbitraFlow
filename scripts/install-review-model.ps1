# Download the pinned public weights only. Never send case data or credentials.
$ErrorActionPreference = "Stop"
$folder = "$PSScriptRoot/../backend/.data"
$path = "$folder/Qwen3-0.6B-Q8_0.gguf"
$expected = "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"
if (!(Test-Path -LiteralPath "$folder")) {
    New-Item -ItemType Directory -Path "$folder" | Out-Null
}
if (!(Test-Path -LiteralPath "$path")) {
    $url = "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf"
    & curl.exe --fail --location --retry 2 --output "$path" "$url"
    if ($LASTEXITCODE) { throw "Download incomplete." }
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath "$path").Hash -ne $expected) {
    throw "Model hash mismatch. Inspect the local file before retrying."
}
Write-Host "Verified Qwen3-0.6B. Start review.ps1 with -WithAssistant."
