param(
    [ValidateSet('classic', 'conversation')][string]$ChatMode,
    [switch]$Simulated
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

function Invoke-Checked([string]$Program) {
    & $Program @args
    if ($LASTEXITCODE -ne 0) {
        throw "$(Split-Path -Leaf $Program) failed with exit code $LASTEXITCODE."
    }
}

function Install-Package([string]$Id) {
    $packageManager = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $packageManager) {
        throw 'Windows Package Manager (App Installer) is required.'
    }
    Invoke-Checked $packageManager.Source install --id $Id --exact --source winget --silent --accept-source-agreements --accept-package-agreements @args
}

function Test-X64Python([string]$Candidate) {
    if (-not (Test-Path -LiteralPath $Candidate)) { return $false }
    $target = & $Candidate -c 'import sysconfig; print(sysconfig.get_platform())'
    return ($LASTEXITCODE -eq 0 -and $target -eq 'win-amd64')
}

function Find-Python {
    foreach ($key in @('HKCU:', 'HKLM:')) {
        $path = "$key\Software\Python\PythonCore\3.14\InstallPath"
        if (Test-Path $path) {
            $candidate = Join-Path ((Get-Item $path).GetValue('')) 'python.exe'
            if (Test-X64Python $candidate) { return $candidate }
        }
    }
}

function Find-Lms {
    foreach ($path in @("$env:USERPROFILE\.lmstudio\bin\lms.exe", "$env:LOCALAPPDATA\lm-studio\bin\lms.exe")) {
        if (Test-Path -LiteralPath $path) { return $path }
    }
    $command = Get-Command lms.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
}

function Read-LocalModels {
    try {
        $headers = @{}
        if ($env:LLMP3_MODEL_API_KEY) { $headers.Authorization = "Bearer $env:LLMP3_MODEL_API_KEY" }
        $result = Invoke-RestMethod -UseBasicParsing -Uri 'http://127.0.0.1:1234/v1/models' -Headers $headers -TimeoutSec 3
        return $result
    } catch {
        return $null
    }
}

function Start-LocalModel {
    $modelId = 'qwen3.5-9b'
    $modelRepo = 'lmstudio-community/Qwen3.5-9B-GGUF'
    $models = Read-LocalModels
    if ($models.data.id -contains $modelId) { return }

    $lms = Find-Lms
    if (-not $lms) {
        Write-Host 'Installing the LM Studio local model runtime.'
        $setup = Join-Path $runtime 'install-llmster.ps1'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://lmstudio.ai/install.ps1' -OutFile $setup
        $env:LMS_NO_MODIFY_PATH = '1'
        Invoke-Checked powershell.exe -NoProfile -ExecutionPolicy Bypass -File $setup
        $lms = Find-Lms
        if (-not $lms) { throw 'The LM Studio CLI was not found after installation.' }
    }
    if (-not $models) {
        Invoke-Checked $lms daemon up
    }
    Write-Host 'Preparing Qwen3.5-9B. The first download may take a while.'
    Invoke-Checked $lms get "$modelRepo@q4_k_m" --gguf --yes
    Invoke-Checked $lms load $modelRepo --identifier $modelId --context-length 4096 --yes
    if (-not $models) {
        Invoke-Checked $lms server start --port 1234 --bind 127.0.0.1
    }
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        $models = Read-LocalModels
        if ($models.data.id -contains $modelId) { return }
        Start-Sleep -Seconds 1
    }
    throw 'The local model server did not make Qwen3.5-9B available.'
}

function Start-ArmModel {
    $models = Read-LocalModels
    if ($models.data.id -contains 'qwen3.5-9b') { return }
    if ($models) { throw 'The local model port is occupied by a server without Qwen3.5-9B.' }

    $release = 'b13405'
    $modelHome = Join-Path $runtime "llama-$release"
    $server = Join-Path $modelHome 'llama-server.exe'
    if (-not (Test-Path -LiteralPath $server)) {
        $archive = Join-Path $runtime "llama-$release-bin-win-cpu-arm64.zip"
        $url = "https://github.com/ggml-org/llama.cpp/releases/download/$release/llama-$release-bin-win-cpu-arm64.zip"
        $expected = 'c17e2d78ad7e232dd3866901f3a4d029e1c2a5e4bc6a436d7a6053effb38472b'
        $stage = Join-Path $runtime ([Guid]::NewGuid().ToString())
        try {
            Invoke-Checked curl.exe --fail --location --retry 2 --output $archive $url
            if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expected) {
                throw 'The llama.cpp download did not match the publisher checksum.'
            }
            New-Item -ItemType Directory -Path $stage | Out-Null
            Invoke-Checked tar.exe -xf $archive -C $stage
            if (-not (Test-Path -LiteralPath (Join-Path $stage 'llama-server.exe'))) {
                throw 'The llama.cpp archive is missing llama-server.exe.'
            }
            Move-Item -LiteralPath $stage -Destination $modelHome
        } finally {
            Remove-Item -LiteralPath $archive, $stage -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    $model = Join-Path $runtime 'Qwen3.5-9B-Q4_K_M.gguf'
    if (-not (Test-Path -LiteralPath $model)) {
        Write-Host 'Downloading Qwen3.5-9B (5.63 GB). The first download may take a while.'
        $download = "$model.download"
        $url = 'https://huggingface.co/lmstudio-community/Qwen3.5-9B-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf?download=true'
        $expected = 'cd76ec205963b3b33350093e6904d9de16c4e666fd104e1f632d25c7f15f2a13'
        try {
            Invoke-Checked curl.exe --fail --location --retry 2 --connect-timeout 20 --speed-time 45 --speed-limit 1024 --output $download $url
            if ((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash -ne $expected) {
                throw 'The Qwen download did not match the publisher checksum.'
            }
            Move-Item -LiteralPath $download -Destination $model
        } finally {
            Remove-Item -LiteralPath $download -Force -ErrorAction SilentlyContinue
        }
    }

    Write-Host 'Loading Qwen3.5-9B with llama.cpp for ARM64.'
    $env:LLMP3_MODEL_API_KEY = Get-OrCreateSecret (Join-Path $runtime 'model-api-key')
    $env:LLAMA_API_KEY = $env:LLMP3_MODEL_API_KEY
    $serverArgs = '--host 127.0.0.1 --port 1234 --alias qwen3.5-9b --ctx-size 4096 --parallel 1 --n-gpu-layers 0 --no-mmproj --no-webui --cors-origins localhost --no-cors-credentials --model "' + $model + '"'
    try {
        $script:armModel = Start-Process -FilePath $server -ArgumentList $serverArgs -WorkingDirectory $modelHome -PassThru -NoNewWindow
    } finally {
        Remove-Item Env:LLAMA_API_KEY -ErrorAction SilentlyContinue
    }
    $deadline = (Get-Date).AddMinutes(20)
    while ((Get-Date) -lt $deadline) {
        if ($armModel.HasExited) { throw "The ARM64 model server exited with code $($armModel.ExitCode)." }
        $models = Read-LocalModels
        if ($models.data.id -contains 'qwen3.5-9b') { return }
        Start-Sleep -Seconds 2
    }
    throw 'The ARM64 model server did not make Qwen3.5-9B available.'
}

function Install-Postgres {
    $pgRoot = Join-Path $runtime 'postgresql-18.7-1'
    $pgBin = Join-Path $pgRoot 'pgsql\bin'
    if (Test-Path -LiteralPath (Join-Path $pgBin 'pg_ctl.exe')) { return $pgBin }

    Write-Host 'Downloading PostgreSQL 18.7.'
    $url = 'https://get.enterprisedb.com/postgresql/postgresql-18.7-1-windows-x64-binaries.zip'
    $archive = Join-Path $runtime 'postgresql-download.zip'
    $stage = Join-Path $runtime ([Guid]::NewGuid().ToString())
    try {
        $checksum = (Invoke-WebRequest -UseBasicParsing -Uri "$url.sha256").Content
        if ($checksum -is [byte[]]) { $checksum = [Text.Encoding]::ASCII.GetString($checksum) }
        $expected = [regex]::Match($checksum, '\b[0-9a-fA-F]{64}\b').Value
        if (-not $expected) { throw 'The PostgreSQL publisher checksum is unavailable.' }
        Invoke-Checked curl.exe --fail --location --retry 2 --output $archive $url
        if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expected) {
            throw 'The PostgreSQL download did not match the publisher checksum.'
        }
        New-Item -ItemType Directory -Path $stage | Out-Null
        Invoke-Checked tar.exe -xf $archive -C $stage
        if (-not (Test-Path -LiteralPath (Join-Path $stage 'pgsql\bin\pg_ctl.exe'))) {
            throw 'The PostgreSQL archive is missing pg_ctl.exe.'
        }
        Move-Item -LiteralPath $stage -Destination $pgRoot
    } finally {
        Remove-Item -LiteralPath $archive, $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
    return $pgBin
}

function Get-OrCreateSecret([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) {
        $secret = & $python -c 'import secrets; print(secrets.token_hex(32))'
        if ($LASTEXITCODE -ne 0) { throw 'Python could not create a local secret.' }
        Set-Content -LiteralPath $Path -Value $secret -Encoding ascii
    }
    $secret = (Get-Content -LiteralPath $Path -Raw).Trim()
    if ($secret -notmatch '^[0-9a-f]{64}$') { throw 'A local secret file has an invalid value.' }
    return $secret
}

$lock = $null
$api = $null
$gateway = $null
$armModel = $null
$stopDatabase = $false
$result = 0

try {
    $windowsArchitecture = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    if ($windowsArchitecture -notin @('AMD64', 'ARM64')) {
        throw 'This installer requires Windows x64 or Windows 11 ARM64.'
    }
    if ($windowsArchitecture -eq 'ARM64') {
        Write-Host 'Windows ARM64: Python and PostgreSQL use Windows x64 emulation.'
    }

    if (-not $ChatMode) {
        switch (Read-Host 'Choose chat mode: [1] Classic  [2] Conversation (default)') {
            '1' { $ChatMode = 'classic' }
            '2' { $ChatMode = 'conversation' }
            ''  { $ChatMode = 'conversation' }
            default { throw 'Choose 1 or 2.' }
        }
    }
    if (-not $Simulated) {
        if ($windowsArchitecture -eq 'ARM64') {
            $answer = Read-Host 'Run in simulated mode [Enter] or download and run Qwen [Q]'
            if (-not $answer) { $Simulated = $true }
            elseif ($answer -ne 'Q') { throw 'Press Enter for simulated mode or Q for Qwen.' }
        } else {
            $answer = Read-Host 'Run with Qwen [Enter] or use simulated mode without a model download [S]'
            if ($answer -eq 'S') { $Simulated = $true }
            elseif ($answer) { throw 'Press Enter for Qwen or S for simulated mode.' }
        }
    }

    $runtime = Join-Path $env:LOCALAPPDATA 'LLMP3'
    $env:LLMP3_STATE_DIR = Join-Path $runtime 'database'
    $env:XDG_DATA_HOME = Join-Path $runtime 'https'
    $env:XDG_CONFIG_HOME = $env:XDG_DATA_HOME
    $demo = Join-Path $env:LLMP3_STATE_DIR 'demo'
    $pgData = Join-Path $demo 'data'
    New-Item -ItemType Directory -Force -Path $demo | Out-Null
    $lock = [IO.File]::Open((Join-Path $runtime 'installer.lock'), 'OpenOrCreate', 'ReadWrite', 'None')

    $env:Path = "$env:LOCALAPPDATA\Microsoft\WinGet\Links;$env:ProgramFiles\WinGet\Links;$env:Path"
    $python = Join-Path (Get-Location).Path '.venv\Scripts\python.exe'
    if (-not (Test-X64Python $python)) {
        $basePython = Find-Python
        if (-not $basePython) {
            Install-Package 'Python.Python.3.14' --architecture x64
            $basePython = Find-Python
        }
        if (-not $basePython) { throw 'Python 3.14 x64 was not found after installation.' }
        Invoke-Checked $basePython -m venv .venv
    }
    Invoke-Checked $python -m pip install --require-hashes -r backend/requirements-windows.txt

    $caddy = Get-Command caddy.exe -ErrorAction SilentlyContinue
    if (-not $caddy) {
        Install-Package 'CaddyServer.Caddy'
        $caddy = Get-Command caddy.exe -ErrorAction Stop
    }
    $vcRuntime = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
    if ($vcRuntime.Installed -ne 1) { Install-Package 'Microsoft.VCRedist.2015+.x64' --architecture x64 }
    $pgBin = Install-Postgres

    if (-not $Simulated) {
        if ($windowsArchitecture -eq 'ARM64') { Start-ArmModel }
        else { Start-LocalModel }
    }

    $pgCtl = Join-Path $pgBin 'pg_ctl.exe'
    $bootstrapPassword = Join-Path $demo 'bootstrap-password'
    Get-OrCreateSecret $bootstrapPassword | Out-Null
    if (-not (Test-Path -LiteralPath (Join-Path $pgData 'PG_VERSION'))) {
        $initdb = Join-Path $pgBin 'initdb.exe'
        Invoke-Checked $initdb -D $pgData --username=llmp3_bootstrap --encoding=UTF8 --locale=C --auth=scram-sha-256 "--pwfile=$bootstrapPassword"
    }
    & $pgCtl status -D $pgData | Out-Null
    if ($LASTEXITCODE -ne 0) {
        $stopDatabase = $true
        Invoke-Checked $pgCtl start -D $pgData -w -l (Join-Path $demo 'postgres.log') -o '-h 127.0.0.1 -p 55432 -c timezone=UTC -c log_statement=none -c log_min_error_statement=panic -c log_parameter_max_length_on_error=0'
    }
    Invoke-Checked $python -m backend.workshop_admin bootstrap demo
    Invoke-Checked $python -m backend.workshop_admin migrate demo
    Invoke-Checked $python -m backend.workshop_admin seed demo

    $env:APP_DATABASE_URL = (Get-Content -LiteralPath (Join-Path $demo 'runtime.env') -Raw).Trim() -replace '^APP_DATABASE_URL=', ''
    $env:APP_ENV = 'development'
    $env:APP_SECRET_KEY = Get-OrCreateSecret (Join-Path $runtime 'app-secret')
    $env:APP_FRONTEND_ORIGIN = 'https://localhost:8443'
    $env:APP_API_ORIGIN = 'https://localhost:9443'
    $env:APP_CHAT_MODE = $ChatMode
    $env:APP_LLM_MODE = if ($Simulated) { 'simulated' } else { 'lmstudio' }
    Invoke-Checked $caddy.Source validate --config infrastructure/Caddyfile --adapter caddyfile
    $project = (Get-Location).Path
    $api = Start-Process -FilePath $python -ArgumentList 'backend/wsgi.py' -WorkingDirectory $project -PassThru -NoNewWindow
    $gateway = Start-Process -FilePath $caddy.Source -ArgumentList 'run --config infrastructure/Caddyfile --adapter caddyfile' -WorkingDirectory $project -PassThru -NoNewWindow

    $certificate = Join-Path $env:XDG_DATA_HOME 'caddy\pki\authorities\local\root.crt'
    $httpsProbe = @'
import ssl
import sys
from urllib.request import build_opener, HTTPSHandler, ProxyHandler

try:
    context = ssl.create_default_context(cafile=sys.argv[1])
    client = build_opener(ProxyHandler({}), HTTPSHandler(context=context))
    for url in ('https://localhost:8443/', 'https://localhost:9443/api/v1/health'):
        with client.open(url, timeout=2) as response:
            response.read()
except OSError as error:
    print(error)
    sys.exit(1)
'@
    $ready = $false
    $httpsError = 'Caddy did not create its local CA certificate.'
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if ($api.HasExited -or $gateway.HasExited) { throw 'Flask or Caddy stopped during startup.' }
        if (Test-Path -LiteralPath $certificate) {
            $httpsError = & $python -c $httpsProbe $certificate
            if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw "The local website or API did not become ready. $httpsError" }

    $rootCert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($certificate)
    if (-not (Test-Path "Cert:\CurrentUser\Root\$($rootCert.Thumbprint)")) {
        Write-Host 'Windows may ask you to approve the local LLMP3 HTTPS certificate.'
        Invoke-Checked certutil.exe -user -addstore Root $certificate
    }
    Start-Process 'https://localhost:8443'
    Write-Host "LLMP3 is ready in $ChatMode mode ($env:APP_LLM_MODE)."
    Write-Host "Demo logins: $(Join-Path $demo 'demo-login.env')"
    Read-Host 'Press Enter to stop LLMP3' | Out-Null
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    $result = 1
} finally {
    foreach ($process in @($gateway, $api, $armModel)) {
        if ($process -and -not $process.HasExited) {
            Stop-Process -InputObject $process -ErrorAction SilentlyContinue
            $process.WaitForExit()
        }
    }
    if ($stopDatabase) {
        & $pgCtl status -D $pgData | Out-Null
        if ($LASTEXITCODE -eq 0) { & $pgCtl stop -D $pgData -m fast -w | Out-Null }
    }
    if ($lock) { $lock.Dispose() }
}
exit $result
