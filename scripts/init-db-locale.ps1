<#
.SYNOPSIS
    Crée le rôle et la base PostgreSQL de développement à partir de DATABASE_URL (.env).
.DESCRIPTION
    À lancer UNE fois sur un PostgreSQL local. Demande le mot de passe du
    superutilisateur « postgres » ; le mot de passe du rôle applicatif est lu
    dans .env et n'est jamais affiché. Le rôle reçoit CREATEDB (nécessaire à
    pytest pour créer la base de test), sans aucun autre privilège.
#>
param([string]$Psql = "C:\Program Files\PostgreSQL\18\bin\psql.exe", [string]$Superuser = "postgres")

$ErrorActionPreference = "Stop"
$Racine = Split-Path -Parent $PSScriptRoot
$ligne = Get-Content (Join-Path $Racine ".env") | Where-Object { $_ -match '^DATABASE_URL=' } | Select-Object -First 1
if (-not $ligne) { throw "DATABASE_URL absent de .env" }
if ($ligne -notmatch '^DATABASE_URL=postgres(ql)?://([^:]+):([^@]+)@([^:/]+):(\d+)/(.+)$') { throw "DATABASE_URL illisible" }
$Utilisateur, $MotDePasse, $Hote, $Port, $Base = $Matches[2], $Matches[3], $Matches[4], $Matches[5], $Matches[6]
if ($Utilisateur -notmatch '^[a-z_][a-z0-9_]*$' -or $Base -notmatch '^[a-z_][a-z0-9_]*$') { throw "Nom de rôle ou de base invalide" }
$MotDePasseSql = $MotDePasse.Replace("'", "''")

$sql = @"
DO `$`$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$Utilisateur') THEN
    CREATE ROLE $Utilisateur LOGIN CREATEDB PASSWORD '$MotDePasseSql';
  ELSE
    ALTER ROLE $Utilisateur LOGIN CREATEDB PASSWORD '$MotDePasseSql';
  END IF;
END
`$`$;
"@
$fichier = New-TemporaryFile
try {
    # UTF-8 SANS BOM : Windows PowerShell 5.1 ajoute un BOM avec -Encoding utf8, que psql rejette.
    [IO.File]::WriteAllText($fichier, $sql, (New-Object Text.UTF8Encoding($false)))
    & $Psql -U $Superuser -h $Hote -p $Port -v ON_ERROR_STOP=1 -q -f $fichier
    if ($LASTEXITCODE -ne 0) { throw "Création du rôle impossible" }
    $existe = & $Psql -U $Superuser -h $Hote -p $Port -tAc "SELECT 1 FROM pg_database WHERE datname = '$Base'"
    if ($existe -ne "1") {
        & $Psql -U $Superuser -h $Hote -p $Port -v ON_ERROR_STOP=1 -q -c "CREATE DATABASE $Base OWNER $Utilisateur ENCODING 'UTF8'"
    }
    Write-Output "Rôle « $Utilisateur » et base « $Base » prêts sur ${Hote}:$Port."
}
finally { Remove-Item $fichier -Force }
