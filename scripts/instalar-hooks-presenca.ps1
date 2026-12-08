<#
.SYNOPSIS
  Instala (ou remove) os hooks de presença do Skyle nos arquivos globais do Claude Code, do Codex
  e do Antigravity.

.DESCRIPTION
  Mescla os hooks no arquivo global de cada cliente sem apagar o que já existe:
    Claude Code: ~/.claude/settings.json
    Codex:       ~/.codex/hooks.json
    Antigravity: ~/.gemini/config/hooks.json (com -Agente antigravity ou todos; nunca o
                 .agents/hooks.json do projeto, que iria para o repositório)
  Antes de gravar, faz uma cópia de segurança ao lado do arquivo (.bak-AAAAMMDD-HHMMSS).
  Rodar de novo não duplica: entradas antigas do Skyle (skyle-presenca.cmd ou .ps1) são
  substituídas, inclusive as do formato antigo com cmd.exe.
  Não toca nos hooks de projeto (os do ai-memory ficam dentro de cada repositório).
  Compatível com Windows PowerShell 5.1 e PowerShell 7.

  Nenhum caminho passa por cmd.exe nem por bash:
    Claude Code: "command": "powershell.exe" com o restante em "args" (executado sem shell).
    Codex e Antigravity: a mesma linha como texto, que funciona igual em bash, cmd e PowerShell.
  No Antigravity, o Skyle ocupa só o grupo "skyle-presenca" do hooks.json; os outros grupos
  ficam como estão.

.PARAMETER Agente
  ambos (padrão) = Claude Code e Codex; todos inclui o Antigravity.

.PARAMETER Simular
  Mostra o que mudaria, sem gravar nem criar cópias de segurança.

.PARAMETER PastaUsuario
  Pasta onde ficam .claude, .codex e .gemini. O padrão é a pasta do usuário; os testes usam uma
  pasta temporária.

.EXAMPLE
  .\scripts\instalar-hooks-presenca.ps1
  .\scripts\instalar-hooks-presenca.ps1 -Agente codex
  .\scripts\instalar-hooks-presenca.ps1 -Agente antigravity -Simular
  .\scripts\instalar-hooks-presenca.ps1 -Remover
#>
[CmdletBinding()]
param(
    [ValidateSet('ambos', 'todos', 'claude', 'codex', 'antigravity')]
    [string]$Agente = 'ambos',
    [switch]$Remover,
    [switch]$Simular,
    [string]$PastaUsuario = [Environment]::GetFolderPath('UserProfile')
)

$ErrorActionPreference = 'Stop'

$script = Join-Path $PSScriptRoot 'skyle-presenca.ps1'
if (-not (Test-Path -LiteralPath $script)) { throw "Não encontrei $script" }
$script = (Resolve-Path -LiteralPath $script).Path
# A linha do Codex é interpretada por um shell desconhecido: nada que bash, cmd ou PowerShell expandam.
if ($script -notmatch '^[A-Za-z]:\\' -or $script -match '["%&|<>^!$`\x00-\x1F]') {
    throw "O caminho do Skyle tem caracteres que quebram o comando do hook: $script"
}

$eventosClaude = @('SessionStart', 'UserPromptSubmit', 'PostToolUse', 'Notification', 'Stop', 'SessionEnd')
$eventosCodex = @('SessionStart', 'UserPromptSubmit', 'PostToolUse', 'Stop', 'Interrupt', 'SessionEnd')
$eventosAntigravity = @('SessionStart', 'PreToolUse', 'PostToolUse', 'Stop')
$nomeAntigravity = 'skyle-presenca'
$argumentosPowerShell = @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File')

function Get-EntradaClaude {
    return [pscustomobject][ordered]@{
        type    = 'command'
        command = 'powershell.exe'
        args    = @($argumentosPowerShell + @($script, 'claude'))
        timeout = 1
    }
}

function Get-EntradaCodex {
    # Barras normais: o bash não come nenhuma e o PowerShell aceita o caminho igual.
    $linha = 'powershell.exe ' + ($argumentosPowerShell -join ' ') + ' "' + $script.Replace('\', '/') + '" codex'
    return [pscustomobject][ordered]@{
        type           = 'command'
        command        = $linha
        commandWindows = $linha
        timeout        = 1
    }
}

function Get-LinhaAntigravity([string]$evento) {
    # O evento vai como argumento: o script responde ao Antigravity sem ler o stdin.
    return 'powershell.exe ' + ($argumentosPowerShell -join ' ') + ' "' + $script.Replace('\', '/') + '" antigravity ' + $evento
}

function Get-GrupoAntigravity {
    $grupo = [ordered]@{}
    foreach ($evento in $eventosAntigravity) {
        $entrada = [pscustomobject][ordered]@{ type = 'command'; command = (Get-LinhaAntigravity $evento); timeout = 5 }
        # Só PreToolUse e PostToolUse levam matcher; os demais listam os comandos direto.
        if ($evento -in @('PreToolUse', 'PostToolUse')) {
            $grupo[$evento] = @([pscustomobject][ordered]@{ matcher = '*'; hooks = @($entrada) })
        }
        else { $grupo[$evento] = @($entrada) }
    }
    return [pscustomobject]$grupo
}

function Update-HooksAntigravity([string]$caminho) {
    Write-Host "antigravity -> $caminho"
    $raiz = Read-Json $caminho
    if ($raiz.PSObject.Properties.Name -contains $nomeAntigravity) {
        $raiz.PSObject.Properties.Remove($nomeAntigravity)
        Write-Host '  grupo antigo do Skyle removido.'
    }
    if (-not $Remover) {
        $raiz | Add-Member -NotePropertyName $nomeAntigravity -NotePropertyValue (Get-GrupoAntigravity) -Force
    }
    if ($Simular) {
        Write-Host '  simulação: nada foi gravado. Resultado:'
        Write-Host ($raiz | ConvertTo-Json -Depth 32)
        return
    }
    Write-Json $caminho $raiz
    if ($Remover) { Write-Host '  hooks do Skyle removidos.' } else { Write-Host "  $($eventosAntigravity.Count) eventos configurados." }
}

function Test-HookSkyle($hook) {
    if ($null -eq $hook) { return $false }
    $textos = @([string]$hook.command, [string]$hook.commandWindows)
    if ($hook.PSObject.Properties.Name -contains 'args') { $textos += @($hook.args | ForEach-Object { [string]$_ }) }
    foreach ($texto in $textos) {
        if ($texto -match 'skyle-presenca\.(cmd|ps1)') { return $true }
    }
    return $false
}

function Read-Json([string]$caminho) {
    if (-not (Test-Path -LiteralPath $caminho)) { return [pscustomobject]@{} }
    $texto = [IO.File]::ReadAllText($caminho)
    if ([string]::IsNullOrWhiteSpace($texto)) { return [pscustomobject]@{} }
    return ($texto | ConvertFrom-Json)
}

function Write-Json([string]$caminho, $objeto) {
    $pasta = Split-Path -Parent $caminho
    if (-not (Test-Path -LiteralPath $pasta)) { New-Item -ItemType Directory -Path $pasta | Out-Null }
    if (Test-Path -LiteralPath $caminho) {
        $copia = '{0}.bak-{1}' -f $caminho, (Get-Date -Format 'yyyyMMdd-HHmmss')
        Copy-Item -LiteralPath $caminho -Destination $copia
        Write-Host "  cópia de segurança: $copia"
    }
    $json = $objeto | ConvertTo-Json -Depth 32
    [IO.File]::WriteAllText($caminho, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Update-Hooks([string]$caminho, [string]$nomeAgente, [string[]]$eventos) {
    Write-Host "$nomeAgente -> $caminho"
    $raiz = Read-Json $caminho
    if (-not ($raiz.PSObject.Properties.Name -contains 'hooks') -or $null -eq $raiz.hooks) {
        $raiz | Add-Member -NotePropertyName hooks -NotePropertyValue ([pscustomobject]@{}) -Force
    }
    $hooks = $raiz.hooks

    # Remove os hooks do Skyle (de qualquer versão) em todos os eventos, mantendo os demais.
    $removidos = 0
    foreach ($prop in @($hooks.PSObject.Properties)) {
        $grupos = @()
        foreach ($grupo in @($prop.Value)) {
            if ($null -eq $grupo) { continue }
            $todos = @($grupo.hooks)
            $outros = @($todos | Where-Object { -not (Test-HookSkyle $_) })
            $removidos += $todos.Count - $outros.Count
            if ($outros.Count -eq 0 -and $todos.Count -gt 0) { continue }
            if ($outros.Count -ne $todos.Count) { $grupo.hooks = $outros }
            $grupos += $grupo
        }
        if ($grupos.Count -eq 0) { $hooks.PSObject.Properties.Remove($prop.Name) }
        else { $hooks.($prop.Name) = $grupos }
    }
    if ($removidos -gt 0) { Write-Host "  $removidos entradas antigas do Skyle removidas." }

    if (-not $Remover) {
        foreach ($evento in $eventos) {
            $entrada = if ($nomeAgente -eq 'codex') { Get-EntradaCodex } else { Get-EntradaClaude }
            $grupo = [pscustomobject]@{ hooks = @($entrada) }
            $atuais = @()
            if ($hooks.PSObject.Properties.Name -contains $evento) { $atuais = @($hooks.$evento) }
            $hooks | Add-Member -NotePropertyName $evento -NotePropertyValue (@($atuais) + $grupo) -Force
        }
    }

    if (@($hooks.PSObject.Properties).Count -eq 0) { $raiz.PSObject.Properties.Remove('hooks') }
    if ($Simular) {
        Write-Host '  simulação: nada foi gravado. Resultado:'
        Write-Host ($raiz | ConvertTo-Json -Depth 32)
        return
    }
    Write-Json $caminho $raiz
    if ($Remover) { Write-Host '  hooks do Skyle removidos.' } else { Write-Host "  $($eventos.Count) eventos configurados." }
}

if ($Agente -in @('ambos', 'todos', 'claude')) {
    Update-Hooks (Join-Path $PastaUsuario '.claude\settings.json') 'claude' $eventosClaude
}
if ($Agente -in @('ambos', 'todos', 'codex')) {
    Update-Hooks (Join-Path $PastaUsuario '.codex\hooks.json') 'codex' $eventosCodex
}
if ($Agente -in @('todos', 'antigravity')) {
    Update-HooksAntigravity (Join-Path $PastaUsuario '.gemini\config\hooks.json')
}

if (-not $Remover -and -not $Simular) {
    if (-not [Environment]::GetEnvironmentVariable('SKYLE_TOKEN', 'User')) {
        Write-Warning 'A variável SKYLE_TOKEN não está definida no seu usuário: os hooks vão rodar, mas sem enviar nada.'
    }
    Write-Host ''
    Write-Host 'Pronto. Feche o Claude, o Codex e o Antigravity por completo (Sair, no ícone da bandeja) e abra de novo.'
    Write-Host 'No Codex, abra /hooks e confie na definição nova se ele pedir.'
}
