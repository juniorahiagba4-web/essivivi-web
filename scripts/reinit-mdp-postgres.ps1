<#
.SYNOPSIS
    Réinitialise le mot de passe oublié du superutilisateur « postgres » (PostgreSQL local Windows).
.DESCRIPTION
    À lancer dans un PowerShell ADMINISTRATEUR :
        powershell -ExecutionPolicy Bypass -File D:\essivivi-web\scripts\reinit-mdp-postgres.ps1

    1. Sauvegarde pg_hba.conf.
    2. Autorise TEMPORAIREMENT l'utilisateur « postgres » sans mot de passe, depuis
       cette machine uniquement (127.0.0.1 et ::1), puis redémarre le service.
    3. Demande le nouveau mot de passe (saisie masquée) et l'applique.
    4. Crée le rôle et la base de l'application (scripts/init-db-locale.ps1).
    5. Restaure TOUJOURS pg_hba.conf d'origine et redémarre le service, même en cas d'erreur.
#>
param(
    [string]$Service = "postgresql-x64-18",
    [string]$DataDir = "C:\Program Files\PostgreSQL\18\data",
    [string]$Psql = "C:\Program Files\PostgreSQL\18\bin\psql.exe"
)

$ErrorActionPreference = "Stop"

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Lancez ce script dans un PowerShell ouvert en tant qu'administrateur." }

$hba = Join-Path $DataDir "pg_hba.conf"
if (-not (Test-Path $hba)) { throw "pg_hba.conf introuvable : $hba" }

$secure1 = Read-Host "Nouveau mot de passe pour 'postgres' (12 caractères minimum)" -AsSecureString
$secure2 = Read-Host "Confirmez le mot de passe" -AsSecureString
$clair1 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure1))
$clair2 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure2))
if ($clair1 -ne $clair2) { throw "Les deux saisies diffèrent." }
if ($clair1.Length -lt 12) { throw "Mot de passe trop court (12 caractères minimum)." }

$sauvegarde = "$hba.bak-$(Get-Date -Format yyyyMMddHHmmss)"
Copy-Item $hba $sauvegarde
$sqlTemp = New-TemporaryFile
try {
    # Règles temporaires en tête de fichier (la première règle qui correspond s'applique).
    $original = [IO.File]::ReadAllLines($hba)
    $temporaire = @(
        "host    all    postgres    127.0.0.1/32    trust    # TEMPORAIRE reinit-mdp-postgres",
        "host    all    postgres    ::1/128         trust    # TEMPORAIRE reinit-mdp-postgres"
    ) + $original
    [IO.File]::WriteAllLines($hba, $temporaire, (New-Object Text.UTF8Encoding($false)))
    Restart-Service $Service
    Write-Output "Accès temporaire activé (machine locale uniquement)."

    $echappe = $clair1.Replace("'", "''")
    [IO.File]::WriteAllText($sqlTemp, "ALTER USER postgres PASSWORD '$echappe';", (New-Object Text.UTF8Encoding($false)))
    & $Psql -U postgres -h 127.0.0.1 -v ON_ERROR_STOP=1 -q -f $sqlTemp
    if ($LASTEXITCODE -ne 0) { throw "Échec du changement de mot de passe." }
    Write-Output "Mot de passe de 'postgres' changé."

    & (Join-Path $PSScriptRoot "init-db-locale.ps1") -Psql $Psql
}
finally {
    Remove-Item $sqlTemp -Force -ErrorAction SilentlyContinue
    Copy-Item $sauvegarde $hba -Force
    Restart-Service $Service
    if (Select-String -Path $hba -Pattern "TEMPORAIRE reinit-mdp-postgres" -Quiet) {
        Write-Warning "ATTENTION : règles temporaires encore présentes dans $hba, retirez-les à la main !"
    } else {
        Write-Output "pg_hba.conf d'origine restauré (sauvegarde : $sauvegarde)."
    }
    $clair1 = $null; $clair2 = $null
}
