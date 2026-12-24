<#
.SYNOPSIS
    Équivalent Windows du Makefile. Usage : ./scripts/dev.ps1 <cible>
.EXAMPLE
    ./scripts/dev.ps1 check
#>
param([Parameter(Position = 0)][string]$Cible = "help")

$ErrorActionPreference = "Stop"
$Racine = Split-Path -Parent $PSScriptRoot
$Back = Join-Path $Racine "backend"
$Front = Join-Path $Racine "frontend"

function Invoke-Dans([string]$Dossier, [scriptblock]$Bloc) {
    Push-Location $Dossier
    try {
        & $Bloc
        if ($LASTEXITCODE -ne 0) { throw "Échec (code $LASTEXITCODE)" }
    }
    finally { Pop-Location }
}

$Cibles = [ordered]@{
    "up"             = { Invoke-Dans $Racine { docker compose up -d --build } }
    "down"           = { Invoke-Dans $Racine { docker compose down } }
    "logs"           = { Invoke-Dans $Racine { docker compose logs -f --tail=100 } }
    "install"        = {
        Invoke-Dans $Back { uv sync --frozen }
        Invoke-Dans $Front { npm ci }
        Invoke-Dans $Back { uv run pre-commit install --config ../.pre-commit-config.yaml }
    }
    "migrate"        = { Invoke-Dans $Back { uv run python manage.py migrate } }
    "makemigrations" = { Invoke-Dans $Back { uv run python manage.py makemigrations } }
    "seed"           = { Invoke-Dans $Back { uv run python manage.py seed_demo } }
    "shell"          = { Invoke-Dans $Back { uv run python manage.py shell } }
    "lint"           = {
        Invoke-Dans $Back { uv run ruff check .; if ($?) { uv run ruff format --check . } }
        Invoke-Dans $Front { npm run lint; if ($?) { npm run format:check } }
    }
    "format"         = {
        Invoke-Dans $Back { uv run ruff format .; uv run ruff check --fix . }
        Invoke-Dans $Front { npm run format }
    }
    "typecheck"      = {
        Invoke-Dans $Back { uv run mypy . }
        Invoke-Dans $Front { npm run typecheck }
    }
    "test-back"      = { Invoke-Dans $Back { uv run pytest --cov --cov-report=term-missing } }
    "test-front"     = { Invoke-Dans $Front { npm test } }
    "test"           = { & $Cibles["test-back"]; & $Cibles["test-front"] }
    "check"          = { & $Cibles["lint"]; & $Cibles["typecheck"]; & $Cibles["test"] }
    "schema"         = { Invoke-Dans $Back { uv run python manage.py spectacular --validate --fail-on-warn --file ../openapi.yaml } }
    "audit"          = {
        Invoke-Dans $Back {
            $req = Join-Path $env:TEMP "essivivi-req.txt"
            uv export --frozen --no-hashes --format requirements-txt | Out-File -Encoding utf8 $req
            uv run pip-audit -r $req
            if ($?) { uv run bandit -c pyproject.toml -r apps config }
        }
        Invoke-Dans $Front { npm audit --audit-level=high }
    }
    "precommit"      = { Invoke-Dans $Back { uv run pre-commit run --all-files --config ../.pre-commit-config.yaml } }
}

if ($Cible -eq "help" -or -not $Cibles.Contains($Cible)) {
    Write-Output "Cibles disponibles : $($Cibles.Keys -join ', ')"
    exit 0
}
& $Cibles[$Cible]
