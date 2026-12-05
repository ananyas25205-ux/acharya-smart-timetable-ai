$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path -LiteralPath '.env')) {
    $random = [byte[]]::new(32)
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($random) } finally { $rng.Dispose() }
    $password = [BitConverter]::ToString($random).Replace('-','')
    $template = [IO.File]::ReadAllText((Join-Path (Get-Location) '.env.example'))
    [IO.File]::WriteAllText((Join-Path (Get-Location) '.env'),[regex]::Replace($template,'(?m)^POSTGRES_PASSWORD=\r?$',"POSTGRES_PASSWORD=$password"))
}
docker compose up -d --build --wait
if ($LASTEXITCODE -ne 0) { throw 'Compose startup failed.' }
docker compose exec -T backend alembic current
