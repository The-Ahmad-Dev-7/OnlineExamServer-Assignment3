param(
    [ValidateSet("smoke", "mid", "full")]
    [string]$Profile = "smoke",
    [int]$Reps = 0,
    [string]$OutputRoot = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = [IO.Path]::GetFullPath($PSScriptRoot)
$ResultsRoot = [IO.Path]::GetFullPath((Join-Path $ProjectRoot "results"))

if ($Reps -eq 0) {
    $Reps = if ($Profile -eq "smoke") { 2 } else { 5 }
}
if ($Reps -lt 1) {
    throw "Reps must be at least 1."
}

if (Get-Command python -ErrorAction SilentlyContinue) {
    $PythonExe = (Get-Command python).Source
    $PythonPrefix = @()
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonExe = (Get-Command py).Source
    $PythonPrefix = @("-3")
} else {
    throw "Python was not found. Install no software through this script; run it where Python is already available."
}

if ([string]::IsNullOrWhiteSpace($OutputRoot)) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss-fff"
    $OutputRoot = Join-Path $ResultsRoot "repro-$Profile-$stamp"
} elseif (-not [IO.Path]::IsPathRooted($OutputRoot)) {
    $OutputRoot = Join-Path $ProjectRoot $OutputRoot
}
$OutputRoot = [IO.Path]::GetFullPath($OutputRoot)
$resultsPrefix = $ResultsRoot + [IO.Path]::DirectorySeparatorChar
if (-not $OutputRoot.StartsWith($resultsPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Output must be a new subdirectory of $ResultsRoot so original evidence stays untouched."
}
if (Test-Path -LiteralPath $OutputRoot) {
    throw "Output already exists; choose a fresh directory: $OutputRoot"
}

function Invoke-Python {
    param([Parameter(Mandatory = $true)][string[]]$PythonArgs)
    $allArgs = @($script:PythonPrefix) + @($PythonArgs)
    & $script:PythonExe @allArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Python command failed with exit code ${LASTEXITCODE}: $($PythonArgs -join ' ')"
    }
}

$experiments = if ($Profile -eq "smoke") {
    @("E1", "E2", "E3", "E5")
} else {
    @("E1", "E2", "E3", "E4", "E5", "E6", "E8")
}

$locationPushed = $false
$runFailed = $false
try {
    New-Item -ItemType Directory -Path $OutputRoot | Out-Null
    Push-Location $ProjectRoot
    $locationPushed = $true

    Write-Host "Checking graph dependencies. If missing, run: python -m pip install -r requirements.txt"
    Invoke-Python @("-c", "import numpy, matplotlib")
    Write-Host "== Unit and regression tests =="
    Invoke-Python @("-m", "unittest", "discover", "-s", "tests", "-t", ".", "-q")

    foreach ($experiment in $experiments) {
        $experimentOut = Join-Path $OutputRoot $experiment
        Write-Host "== $experiment (profile=$Profile reps=$Reps) =="
        Invoke-Python @("-m", "experiments.experiments", $experiment,
                        "--profile", $Profile, "--reps", "$Reps", "--out", $experimentOut)
        Invoke-Python @("-m", "analysis.process", "--dir", $experimentOut)
    }

    Write-Host "== Analytical reference model =="
    $capacityArgs = @("-m", "analysis.capacity_model", "--service-ms", "6",
                      "--save-rate", "66", "--spike-rate", "400",
                      "--p-synloss", "0.02", "--rtt-ms", "120", "--conn-rate", "200")
    $capacityCommand = @($PythonPrefix) + $capacityArgs
    $capacityOutput = & $PythonExe @capacityCommand
    if ($LASTEXITCODE -ne 0) {
        throw "Analytical model failed with exit code $LASTEXITCODE."
    }
    $capacityOutput | Set-Content -LiteralPath (Join-Path $OutputRoot "capacity_model.txt")

    Write-Host "Completed. New results are under $OutputRoot"
} catch {
    [Console]::Error.WriteLine("$($_.Exception.Message) Partial outputs, if any, are preserved under $OutputRoot.")
    $runFailed = $true
} finally {
    if ($locationPushed) {
        Pop-Location
    }
}

if ($runFailed) {
    exit 1
}
