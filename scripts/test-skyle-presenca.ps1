#requires -Version 5.1
<#
  Testes do hook de presença pelo caminho real de execução (Windows).

  O que é verificado:
    - o instalador gera entradas sem cmd.exe, remove as antigas e preserva os outros hooks;
    - o comando gerado roda como o Claude Code roda (processo iniciado sem shell, com args),
      e a linha do Codex roda igual dentro do Git Bash (bash -c), do cmd e do PowerShell;
    - um stdin hostil (->, >, <, &, |, ^, %PATH%, $(whoami), aspas, acentos, quebra de linha)
      chega intacto ao servidor de teste, nada é executado e nenhum arquivo surge na pasta atual;
    - exit 0, stdout e stderr vazios e tempo de cada execução.

  Não usa Node: um .js que inicia o PowerShell é bloqueado por antivírus corporativos.
  Sem Git Bash, os casos de bash são pulados.
  Uso: powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\test-skyle-presenca.ps1
#>
$ErrorActionPreference = 'Stop'

$scriptPath = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'skyle-presenca.ps1'))
$instaladorPath = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot 'instalar-hooks-presenca.ps1'))
$utf8 = New-Object System.Text.UTF8Encoding($false)
# O \" logo no início do prompt deixa o resto fora das aspas para o cmd, como nos JSON reais
# que criaram os arquivos-lixo; as linhas seguintes testam comandos soltos.
$payload = '{"hook_event_name":"UserPromptSubmit","cwd":"C:\\Projetos\\área teste","prompt":"x\" -> zz_seta & echo EXECUTOU > zz_eco | more ^ x %PATH% $(whoami) `whoami` ; New-Item zz_ps ''simples'' < zz_entrada tuple[float dict[str getBlockFieldForUnit() 0xC8A08000 ação ç ü 日本 \"fim"}' +
    "`r`necho EXECUTOU > zz_linha`r`nab -> zz_seta2`r`n"
$payloadBytes = $utf8.GetBytes($payload)
$payloadBase64 = [Convert]::ToBase64String($payloadBytes)
$serverSource = @'
using System;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

public sealed class SkyleFakeHttpServer : IDisposable
{
    private readonly TcpListener listener;
    private readonly int delayMilliseconds;
    private readonly int statusCode;
    private readonly ManualResetEventSlim requestSeen = new ManualResetEventSlim(false);
    private TcpClient acceptedClient;
    private string requestHeaders;
    private byte[] requestBody;

    public SkyleFakeHttpServer(int status, int delayMs)
    {
        statusCode = status;
        delayMilliseconds = delayMs;
        listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        Port = ((IPEndPoint)listener.LocalEndpoint).Port;
        Task.Run((Action)ServeOne);
    }

    public int Port { get; private set; }
    public bool HasRequest { get { return requestSeen.IsSet; } }
    public string Headers { get { return requestHeaders; } }
    public byte[] Body { get { return requestBody; } }

    public bool WaitForRequest(int milliseconds) { return requestSeen.Wait(milliseconds); }

    private static string ReadLine(NetworkStream stream)
    {
        var bytes = new MemoryStream();
        int previous = -1;
        while (true)
        {
            int value = stream.ReadByte();
            if (value < 0) throw new EndOfStreamException();
            if (previous == 13 && value == 10)
            {
                byte[] line = bytes.ToArray();
                return Encoding.ASCII.GetString(line, 0, Math.Max(0, line.Length - 1));
            }
            bytes.WriteByte((byte)value);
            previous = value;
            if (bytes.Length > 65536) throw new InvalidDataException("HTTP line too long");
        }
    }

    private static byte[] ReadExactly(NetworkStream stream, int count)
    {
        byte[] result = new byte[count];
        int offset = 0;
        while (offset < count)
        {
            int read = stream.Read(result, offset, count - offset);
            if (read == 0) throw new EndOfStreamException();
            offset += read;
        }
        return result;
    }

    private static byte[] ReadBody(NetworkStream stream, string headers)
    {
        foreach (string line in headers.Split(new[] { "\r\n" }, StringSplitOptions.RemoveEmptyEntries))
        {
            int separator = line.IndexOf(':');
            if (separator < 0) continue;
            string name = line.Substring(0, separator).Trim();
            string value = line.Substring(separator + 1).Trim();
            if (name.Equals("Content-Length", StringComparison.OrdinalIgnoreCase))
                return ReadExactly(stream, int.Parse(value, CultureInfo.InvariantCulture));
            if (name.Equals("Transfer-Encoding", StringComparison.OrdinalIgnoreCase) && value.IndexOf("chunked", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                using (var body = new MemoryStream())
                {
                    while (true)
                    {
                        string chunkLine = ReadLine(stream);
                        int extension = chunkLine.IndexOf(';');
                        string sizeText = extension >= 0 ? chunkLine.Substring(0, extension) : chunkLine;
                        int size = int.Parse(sizeText, NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                        if (size == 0)
                        {
                            while (ReadLine(stream).Length != 0) { }
                            return body.ToArray();
                        }
                        byte[] chunk = ReadExactly(stream, size);
                        body.Write(chunk, 0, chunk.Length);
                        if (ReadLine(stream).Length != 0) throw new InvalidDataException("Invalid chunk terminator");
                    }
                }
            }
        }
        return new byte[0];
    }

    private void ServeOne()
    {
        try
        {
            acceptedClient = listener.AcceptTcpClient();
            using (NetworkStream stream = acceptedClient.GetStream())
            {
                var headerBuilder = new StringBuilder();
                headerBuilder.Append(ReadLine(stream)).Append("\r\n");
                while (true)
                {
                    string line = ReadLine(stream);
                    if (line.Length == 0) break;
                    headerBuilder.Append(line).Append("\r\n");
                    if (headerBuilder.Length > 65536) throw new InvalidDataException("HTTP headers too long");
                }
                requestHeaders = headerBuilder.ToString();
                requestBody = ReadBody(stream, requestHeaders);
                requestSeen.Set();
                if (delayMilliseconds > 0) Thread.Sleep(delayMilliseconds);
                string reason = statusCode == 204 ? "No Content" : statusCode == 500 ? "Internal Server Error" : "OK";
                byte[] response = Encoding.ASCII.GetBytes("HTTP/1.1 " + statusCode.ToString(CultureInfo.InvariantCulture) + " " + reason + "\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
                stream.Write(response, 0, response.Length);
            }
        }
        catch
        {
            requestSeen.Set();
        }
        finally
        {
            if (acceptedClient != null) acceptedClient.Close();
        }
    }

    public void Dispose()
    {
        try { listener.Stop(); } catch { }
        if (acceptedClient != null) try { acceptedClient.Close(); } catch { }
    }
}
'@


Add-Type -TypeDefinition $serverSource -Language CSharp

function Assert-True {
    param([bool]$Condition, [string]$Message)
    if (-not $Condition) { throw $Message }
}

$tempRoot = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath()).TrimEnd([System.IO.Path]::DirectorySeparatorChar) + [System.IO.Path]::DirectorySeparatorChar
$criadas = New-Object System.Collections.Generic.List[string]

function New-TestDirectory {
    param([string]$Prefix)
    $directory = [System.IO.Path]::GetFullPath((Join-Path $tempRoot ($Prefix + [Guid]::NewGuid().ToString('N'))))
    Assert-True ($directory.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase)) 'O diretório de teste saiu da raiz temporária.'
    [void][System.IO.Directory]::CreateDirectory($directory)
    $criadas.Add($directory)
    return $directory
}

function Remove-TestDirectories {
    foreach ($directory in $criadas) {
        $resolved = [System.IO.Path]::GetFullPath($directory)
        if (-not $resolved.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase)) { continue }
        if (Test-Path -LiteralPath $resolved) { Remove-Item -LiteralPath $resolved -Recurse -Force }
    }
}

function Find-GitBash {
    $git = Get-Command git.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    $candidatos = @()
    if ($git) {
        $pasta = Split-Path -Parent $git.Source
        $candidatos += (Join-Path $pasta '..\bin\bash.exe'), (Join-Path $pasta '..\..\bin\bash.exe'), (Join-Path $pasta '..\usr\bin\bash.exe'), (Join-Path $pasta '..\..\usr\bin\bash.exe')
    }
    $candidatos += (Join-Path $env:ProgramFiles 'Git\bin\bash.exe')
    foreach ($candidato in $candidatos) {
        # Nunca o bash.exe do System32 (WSL): o Claude Code usa o Git Bash.
        if ((Test-Path -LiteralPath $candidato) -and ($candidato -notmatch '\\System32\\')) {
            return [System.IO.Path]::GetFullPath($candidato)
        }
    }
    return $null
}

$bash = Find-GitBash
$ferramentas = New-TestDirectory 'skyle-hook-ferramentas-'

# Aspas de um argumento pelas regras do Windows (CommandLineToArgvW), as mesmas que o
# Node e o libuv usam ao iniciar um processo com uma lista de argumentos.
function ConvertTo-ArgumentoWindows([string]$Valor) {
    if ($Valor.Length -gt 0 -and $Valor -notmatch '[\s"]') { return $Valor }
    $saida = New-Object System.Text.StringBuilder
    [void]$saida.Append('"')
    $barras = 0
    foreach ($c in $Valor.ToCharArray()) {
        if ($c -eq '\') { $barras++; continue }
        if ($c -eq '"') { [void]$saida.Append('\', 2 * $barras + 1) }
        elseif ($barras -gt 0) { [void]$saida.Append('\', $barras) }
        $barras = 0
        [void]$saida.Append($c)
    }
    if ($barras -gt 0) { [void]$saida.Append('\', 2 * $barras) }
    [void]$saida.Append('"')
    return $saida.ToString()
}

# Inicia o hook como cada cliente inicia, sem shell no processo de teste, e devolve o resultado.
function Start-Processo {
    param([string]$Modo, $Config, [string]$Cwd)
    switch ($Modo) {
        'direto' {
            # Claude Code: command + args, sem shell.
            $exe = $Config.command
            $linhaArgs = (@($Config.args) | ForEach-Object { ConvertTo-ArgumentoWindows ([string]$_) }) -join ' '
        }
        'bash' { $exe = $bash; $linhaArgs = '-c ' + (ConvertTo-ArgumentoWindows $Config.linha) }
        'cmd' { $exe = $env:ComSpec; $linhaArgs = '/d /s /c "' + $Config.linha + '"' }
        'powershell' { $exe = 'powershell.exe'; $linhaArgs = '-NoProfile -NonInteractive -Command ' + (ConvertTo-ArgumentoWindows $Config.linha) }
        default { throw "modo desconhecido: $Modo" }
    }
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $exe
    $info.Arguments = $linhaArgs
    $info.WorkingDirectory = $Cwd
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $processo = New-Object System.Diagnostics.Process
    $processo.StartInfo = $info
    $relogio = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        [void]$processo.Start()
        $saidaTarefa = $processo.StandardOutput.BaseStream.CopyToAsync(($saidaMem = New-Object System.IO.MemoryStream))
        $erroTarefa = $processo.StandardError.BaseStream.CopyToAsync(($erroMem = New-Object System.IO.MemoryStream))
        try { $processo.StandardInput.BaseStream.Write($payloadBytes, 0, $payloadBytes.Length) } catch [System.IO.IOException] { }
        $processo.StandardInput.Close()
        if (-not $processo.WaitForExit(5000)) { $processo.Kill(); throw "[$Modo] o processo passou de 5 s." }
        $saidaTarefa.Wait(); $erroTarefa.Wait()
        $relogio.Stop()
        return [pscustomobject]@{
            Status = $processo.ExitCode
            Stdout = $utf8.GetString($saidaMem.ToArray())
            Stderr = $utf8.GetString($erroMem.ToArray())
            Ms = [int]$relogio.Elapsed.TotalMilliseconds
        }
    }
    finally { $processo.Dispose() }
}

function Install-Hooks {
    param([string]$Instalador, [string]$Pasta, [switch]$Remover, [string]$Agente = 'ambos', [switch]$Simular)
    $argumentos = @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', $Instalador, '-PastaUsuario', $Pasta, '-Agente', $Agente)
    if ($Remover) { $argumentos += '-Remover' }
    if ($Simular) { $argumentos += '-Simular' }
    $saida = & powershell.exe @argumentos
    Assert-True ($LASTEXITCODE -eq 0) ("O instalador falhou: " + ($saida -join ' '))
}

function Read-JsonFile([string]$Caminho) {
    return ([System.IO.File]::ReadAllText($Caminho) | ConvertFrom-Json)
}

function Get-HooksSkyle($Raiz) {
    $lista = @()
    if ($null -eq $Raiz.hooks) { return $lista }
    foreach ($prop in $Raiz.hooks.PSObject.Properties) {
        foreach ($grupo in @($prop.Value)) {
            foreach ($hook in @($grupo.hooks)) {
                $texto = ([string]$hook.command) + ' ' + ([string]$hook.commandWindows) + ' ' + (@($hook.args) -join ' ')
                if ($texto -match 'skyle-presenca') { $lista += [pscustomobject]@{ Evento = $prop.Name; Hook = $hook } }
            }
        }
    }
    return $lista
}

# Configuração gerada pelo instalador para um script; é o que os testes executam.
function New-Configuracao {
    param([string]$Instalador)
    $perfil = New-TestDirectory 'skyle-hook-perfil-'
    Install-Hooks $Instalador $perfil
    $claude = Get-HooksSkyle (Read-JsonFile (Join-Path $perfil '.claude\settings.json')) | Select-Object -First 1
    $codex = Get-HooksSkyle (Read-JsonFile (Join-Path $perfil '.codex\hooks.json')) | Select-Object -First 1
    $direto = Join-Path $perfil 'direto.json'
    $linha = Join-Path $perfil 'linha.json'
    [System.IO.File]::WriteAllText($direto, (@{ command = $claude.Hook.command; args = @($claude.Hook.args) } | ConvertTo-Json -Compress), $utf8)
    [System.IO.File]::WriteAllText($linha, (@{ linha = $codex.Hook.commandWindows } | ConvertTo-Json -Compress), $utf8)
    return [pscustomobject]@{ Direto = $direto; Linha = $linha; Claude = $claude.Hook; Codex = $codex.Hook; Perfil = $perfil }
}

function Invoke-Hook {
    param(
        [string]$Modo,
        $Config,
        [int]$Port,
        [string]$Token = 'token-de-teste-falso',
        [switch]$WithoutToken,
        [string]$ArquivoConfig,
        # O Antigravity espera uma resposta fixa em stdout; Claude Code e Codex, nada.
        [string]$Saida = ''
    )
    $cwd = New-TestDirectory 'skyle-hook-cwd-'
    if (-not $ArquivoConfig) { $ArquivoConfig = if ($Modo -eq 'direto') { $Config.Direto } else { $Config.Linha } }
    $tokenAnterior = $env:SKYLE_TOKEN
    $portaAnterior = $env:SKYLE_PRESENCA_PORTA
    try {
        $env:SKYLE_PRESENCA_PORTA = $Port.ToString([CultureInfo]::InvariantCulture)
        if ($WithoutToken) { Remove-Item Env:SKYLE_TOKEN -ErrorAction SilentlyContinue } else { $env:SKYLE_TOKEN = $Token }
        $r = Start-Processo $Modo (Read-JsonFile $ArquivoConfig) $cwd
    }
    finally {
        $env:SKYLE_TOKEN = $tokenAnterior
        $env:SKYLE_PRESENCA_PORTA = $portaAnterior
    }
    $stdout = $r.Stdout
    $stderr = $r.Stderr
    Assert-True ($r.Status -eq 0) "[$Modo] exit code $($r.Status). stderr: $stderr"
    Assert-True ($stdout.Trim() -ceq $Saida) "[$Modo] stdout inesperado: $stdout"
    if ($Saida -eq '') { Assert-True ($stdout.Length -eq 0) "[$Modo] o hook escreveu em stdout: $stdout" }
    Assert-True ($stderr.Length -eq 0) "[$Modo] o hook escreveu em stderr: $stderr"
    $sobras = @(Get-ChildItem -LiteralPath $cwd -Force)
    Assert-True ($sobras.Count -eq 0) ("[$Modo] surgiram arquivos na pasta atual: " + (($sobras | ForEach-Object { $_.Name }) -join ', '))
    return $r.Ms
}

function Assert-Request {
    param([SkyleFakeHttpServer]$Server, [string]$Agent, [string]$Token = 'token-de-teste-falso')
    Assert-True ($Server.WaitForRequest(500)) 'O servidor local não recebeu a chamada esperada.'
    Assert-True ($Server.Headers.StartsWith("POST /api/presenca/$Agent HTTP/1.1`r`n", [StringComparison]::Ordinal)) 'Método ou rota incorretos.'
    $authorization = $Server.Headers -split "`r`n" | Where-Object { $_.StartsWith('Authorization:', [StringComparison]::OrdinalIgnoreCase) } | Select-Object -First 1
    Assert-True ($authorization -ceq "Authorization: Bearer $Token") 'O cabeçalho de autorização não contém o token sintético esperado.'
    Assert-True ($Server.Headers -match '(?im)^Content-Type: application/json\r?$') 'O Content-Type não é application/json.'
    Assert-True ([Convert]::ToBase64String($Server.Body) -ceq $payloadBase64) 'O corpo recebido difere do stdin original.'
}

$checks = 0
$tempos = New-Object System.Collections.Generic.List[object]
function Report-Case {
    param([string]$Name, [int]$Milliseconds = -1)
    if ($Milliseconds -ge 0) {
        $tempos.Add([pscustomobject]@{ Caso = $Name; Ms = $Milliseconds })
        Write-Output ('PASS {0}: {1} ms' -f $Name, $Milliseconds)
    }
    else { Write-Output ('PASS {0}' -f $Name) }
    $script:checks++
}

$scriptsAntes = @(Get-ChildItem -LiteralPath $PSScriptRoot -Force | ForEach-Object { $_.Name }) -join '|'

try {
    # --- Instalador -------------------------------------------------------------
    $perfil = New-TestDirectory 'skyle-hook-instalador-'
    [void][System.IO.Directory]::CreateDirectory((Join-Path $perfil '.claude'))
    [void][System.IO.Directory]::CreateDirectory((Join-Path $perfil '.codex'))
    # Formato antigo, já escapado para JSON: cmd.exe /d /c ""C:\Antigo\...\skyle-presenca.cmd" claude"
    $antigo = 'cmd.exe /d /c \"\"C:\\Antigo\\Skyle\\scripts\\skyle-presenca.cmd\" claude\"'
    $claudeAntigo = @"
{
  "model": "manter",
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command", "command": "outro-hook.exe", "args": ["--manter"] } ] },
      { "hooks": [ { "type": "command", "command": "$antigo", "timeout": 1 } ] }
    ],
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [ { "type": "command", "command": "outro-pre.exe" }, { "type": "command", "command": "$antigo", "timeout": 1 } ] }
    ],
    "PostToolUse": [ { "hooks": [ { "type": "command", "command": "$antigo", "timeout": 1 } ] } ]
  }
}
"@
    $codexAntigo = @"
{ "hooks": { "PreToolUse": [ { "hooks": [ { "type": "command", "command": "$antigo", "commandWindows": "$antigo", "timeout": 1 } ] } ] } }
"@
    [System.IO.File]::WriteAllText((Join-Path $perfil '.claude\settings.json'), $claudeAntigo, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $perfil '.codex\hooks.json'), $codexAntigo, $utf8)

    Install-Hooks $instaladorPath $perfil
    Install-Hooks $instaladorPath $perfil
    $textoClaude = [System.IO.File]::ReadAllText((Join-Path $perfil '.claude\settings.json'))
    $textoCodex = [System.IO.File]::ReadAllText((Join-Path $perfil '.codex\hooks.json'))
    foreach ($texto in @($textoClaude, $textoCodex)) {
        Assert-True ($texto -notmatch '(?i)cmd\.exe|skyle-presenca\.cmd') 'Sobrou entrada com cmd.exe depois de instalar.'
    }
    $claudeNovo = $textoClaude | ConvertFrom-Json
    $codexNovo = $textoCodex | ConvertFrom-Json
    Assert-True ($claudeNovo.model -eq 'manter') 'O instalador perdeu outras chaves do settings.json.'
    $eventosClaude = @(Get-HooksSkyle $claudeNovo | ForEach-Object { $_.Evento })
    $eventosCodex = @(Get-HooksSkyle $codexNovo | ForEach-Object { $_.Evento })
    Assert-True ((($eventosClaude | Sort-Object) -join ',') -ceq 'Notification,PostToolUse,SessionEnd,SessionStart,Stop,UserPromptSubmit') ("Eventos do Claude inesperados: " + ($eventosClaude -join ','))
    Assert-True ((($eventosCodex | Sort-Object) -join ',') -ceq 'Interrupt,PostToolUse,SessionEnd,SessionStart,Stop,UserPromptSubmit') ("Eventos do Codex inesperados: " + ($eventosCodex -join ','))
    Assert-True ($textoClaude -match 'outro-hook\.exe' -and $textoClaude -match '--manter' -and $textoClaude -match 'outro-pre\.exe') 'O instalador apagou hooks de terceiros.'
    Assert-True (@($claudeNovo.hooks.PreToolUse).Count -eq 1 -and @($claudeNovo.hooks.PreToolUse[0].hooks).Count -eq 1) 'O PreToolUse de terceiros não ficou só com o hook dele.'
    Assert-True ($null -eq $codexNovo.hooks.PreToolUse) 'O PreToolUse antigo do Skyle continuou no Codex.'
    foreach ($item in (Get-HooksSkyle $claudeNovo)) {
        Assert-True ($item.Hook.command -ceq 'powershell.exe' -and @($item.Hook.args).Count -eq 7 -and $item.Hook.timeout -eq 1) 'Entrada do Claude fora do formato command + args.'
    }
    foreach ($item in (Get-HooksSkyle $codexNovo)) {
        Assert-True ($item.Hook.command -ceq $item.Hook.commandWindows -and $item.Hook.command -notmatch '\\') 'Linha do Codex fora do formato esperado.'
    }
    Report-Case 'Instalador: troca o formato cmd.exe, sem PreToolUse, sem duplicar e preservando outros hooks'

    Install-Hooks $instaladorPath $perfil -Remover
    $semSkyle = [System.IO.File]::ReadAllText((Join-Path $perfil '.claude\settings.json'))
    Assert-True ($semSkyle -notmatch 'skyle-presenca' -and $semSkyle -match 'outro-hook\.exe' -and $semSkyle -match 'outro-pre\.exe') 'O -Remover não removeu só os hooks do Skyle.'
    Assert-True ([System.IO.File]::ReadAllText((Join-Path $perfil '.codex\hooks.json')) -notmatch 'skyle-presenca') 'O -Remover deixou hooks do Skyle no Codex.'
    Report-Case 'Instalador -Remover: tira só os hooks do Skyle'

    # --- Instalador: Antigravity ----------------------------------------------
    $perfilAg = New-TestDirectory 'skyle-hook-antigravity-'
    $hooksAg = Join-Path $perfilAg '.gemini\config\hooks.json'
    [void][System.IO.Directory]::CreateDirectory((Split-Path -Parent $hooksAg))
    $agOriginal = '{ "linter": { "PostToolUse": [ { "matcher": "run_command", "hooks": [ { "command": "./lint.sh" } ] } ] } }'
    [System.IO.File]::WriteAllText($hooksAg, $agOriginal, $utf8)
    Install-Hooks $instaladorPath $perfilAg -Agente antigravity -Simular
    Assert-True ([System.IO.File]::ReadAllText($hooksAg) -ceq $agOriginal) 'A simulação gravou o hooks.json do Antigravity.'
    Install-Hooks $instaladorPath $perfilAg -Agente antigravity
    Install-Hooks $instaladorPath $perfilAg -Agente antigravity
    $agNovo = Read-JsonFile $hooksAg
    Assert-True ($agNovo.linter.PostToolUse[0].hooks[0].command -ceq './lint.sh') 'O instalador apagou hooks de terceiros do Antigravity.'
    $eventosAg = @($agNovo.'skyle-presenca'.PSObject.Properties | ForEach-Object { $_.Name })
    Assert-True (($eventosAg -join ',') -ceq 'SessionStart,PreToolUse,PostToolUse,Stop') ("Eventos do Antigravity inesperados: " + ($eventosAg -join ','))
    Assert-True ($agNovo.'skyle-presenca'.PreToolUse[0].matcher -ceq '*') 'PreToolUse do Antigravity sem matcher.'
    Assert-True ($agNovo.'skyle-presenca'.Stop[0].command -match 'skyle-presenca\.ps1" antigravity Stop$') 'Linha do Stop do Antigravity fora do formato.'
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $perfilAg '.claude'))) 'Com -Agente antigravity, o instalador mexeu no Claude Code.'
    Assert-True (-not (Test-Path -LiteralPath (Join-Path $perfilAg '.agents'))) 'O instalador criou .agents (arquivo de projeto).'
    $linhaPre = Join-Path $perfilAg 'pre.json'
    $linhaStop = Join-Path $perfilAg 'stop.json'
    $linhaPost = Join-Path $perfilAg 'post.json'
    [System.IO.File]::WriteAllText($linhaPre, (@{ linha = $agNovo.'skyle-presenca'.PreToolUse[0].hooks[0].command } | ConvertTo-Json -Compress), $utf8)
    [System.IO.File]::WriteAllText($linhaStop, (@{ linha = $agNovo.'skyle-presenca'.Stop[0].command } | ConvertTo-Json -Compress), $utf8)
    [System.IO.File]::WriteAllText($linhaPost, (@{ linha = $agNovo.'skyle-presenca'.PostToolUse[0].hooks[0].command } | ConvertTo-Json -Compress), $utf8)
    Install-Hooks $instaladorPath $perfilAg -Agente antigravity -Remover
    $agSem = [System.IO.File]::ReadAllText($hooksAg)
    Assert-True ($agSem -notmatch 'skyle-presenca' -and $agSem -match 'lint\.sh') 'O -Remover não tirou só o grupo do Skyle do Antigravity.'
    Report-Case 'Instalador Antigravity: simulação, grupo próprio sem duplicar, terceiros preservados e remoção'

    foreach ($modo in @('cmd', 'powershell', 'bash')) {
        if ($modo -eq 'bash' -and -not $bash) { continue }
        foreach ($caso in @(@($linhaPre, '{"decision":"allow"}'), @($linhaStop, '{"decision":"allow"}'), @($linhaPost, '{}'))) {
            $server = [SkyleFakeHttpServer]::new(204, 0)
            try {
                $ms = Invoke-Hook -Modo $modo -Config $null -Port $server.Port -ArquivoConfig $caso[0] -Saida $caso[1]
                Assert-Request $server 'antigravity'
                Report-Case "Antigravity em $modo responde $($caso[1])" $ms
            }
            finally { $server.Dispose() }
        }
    }
    $ms = Invoke-Hook -Modo powershell -Config $null -Port 1 -ArquivoConfig $linhaPre -Saida '{"decision":"allow"}' -WithoutToken
    Report-Case 'Antigravity sem token e sem servidor ainda responde' $ms

    # --- Caminho real: stdin hostil -------------------------------------------
    $config = New-Configuracao $instaladorPath
    $modos = @(
        @{ Modo = 'direto'; Agente = 'claude'; Nome = 'Claude Code (spawn sem shell, command + args)' },
        @{ Modo = 'bash'; Agente = 'codex'; Nome = 'Linha do Codex em bash -c (Git Bash)' },
        @{ Modo = 'cmd'; Agente = 'codex'; Nome = 'Linha do Codex em cmd /d /s /c' },
        @{ Modo = 'powershell'; Agente = 'codex'; Nome = 'Linha do Codex em powershell -Command' }
    )
    foreach ($caso in $modos) {
        if ($caso.Modo -eq 'bash' -and -not $bash) { Write-Output "SKIP $($caso.Nome): Git Bash não encontrado"; continue }
        $server = [SkyleFakeHttpServer]::new(204, 0)
        try {
            $ms = Invoke-Hook -Modo $caso.Modo -Config $config -Port $server.Port
            Assert-Request $server $caso.Agente
            Report-Case "$($caso.Nome) + stdin hostil" $ms
        }
        finally { $server.Dispose() }
    }

    # --- Controle: o formato antigo pelo Git Bash executa o stdin --------------
    # Prova que este teste detecta o bug: cmd.exe /d /c vira "D:/ C:/" no bash e o cmd lê o stdin.
    if ($bash) {
        $controle = Join-Path $ferramentas 'antigo.json'
        $whereExe = Join-Path $env:SystemRoot 'System32\where.exe'
        [System.IO.File]::WriteAllText($controle, (@{ linha = 'cmd.exe /d /c ""' + $whereExe + '" claude"' } | ConvertTo-Json -Compress), $utf8)
        $cwdControle = New-TestDirectory 'skyle-hook-controle-'
        [void](Start-Processo bash (Read-JsonFile $controle) $cwdControle)
        $lixo = @(Get-ChildItem -LiteralPath $cwdControle -Force | ForEach-Object { $_.Name })
        Assert-True ($lixo -contains 'zz_linha') ('O controle com o formato antigo não reproduziu o bug; o teste não estaria detectando nada. Arquivos: ' + ($lixo -join ', '))
        Report-Case ('Controle: formato antigo pelo Git Bash cria ' + ($lixo -join ', '))
    }

    # --- Script em pasta com espaços e acentos --------------------------------
    $pastaAcentos = New-TestDirectory 'skyle hook-área teste-'
    Copy-Item -LiteralPath $scriptPath -Destination (Join-Path $pastaAcentos 'skyle-presenca.ps1')
    Copy-Item -LiteralPath $instaladorPath -Destination (Join-Path $pastaAcentos 'instalar-hooks-presenca.ps1')
    $configAcentos = New-Configuracao (Join-Path $pastaAcentos 'instalar-hooks-presenca.ps1')
    foreach ($caso in $modos) {
        if ($caso.Modo -eq 'bash' -and -not $bash) { continue }
        $server = [SkyleFakeHttpServer]::new(204, 0)
        try {
            $ms = Invoke-Hook -Modo $caso.Modo -Config $configAcentos -Port $server.Port
            Assert-Request $server $caso.Agente
            Report-Case "Pasta com espaços e acentos, $($caso.Modo)" $ms
        }
        finally { $server.Dispose() }
    }

    # --- Casos sem envio e falhas do servidor (como o Claude Code executa) ----
    $server = [SkyleFakeHttpServer]::new(204, 0)
    try {
        $tokenComExclamacao = 'token!de-teste-falso'
        $ms = Invoke-Hook -Modo direto -Config $config -Port $server.Port -Token $tokenComExclamacao
        Assert-Request $server 'claude' $tokenComExclamacao
        Report-Case 'Token com !' $ms
    }
    finally { $server.Dispose() }

    $server = [SkyleFakeHttpServer]::new(500, 0)
    try {
        $ms = Invoke-Hook -Modo direto -Config $config -Port $server.Port
        Assert-Request $server 'claude'
        Report-Case 'HTTP 500' $ms
    }
    finally { $server.Dispose() }

    $server = [SkyleFakeHttpServer]::new(204, 2000)
    try {
        $ms = Invoke-Hook -Modo direto -Config $config -Port $server.Port
        Assert-True ($server.WaitForRequest(500)) 'O servidor lento não recebeu a chamada.'
        Assert-True ($ms -lt 1000) "Com o servidor lento o hook levou $ms ms; o limite é 1 s."
        Report-Case 'Servidor responde após 2 s (espera limitada)' $ms
    }
    finally { $server.Dispose() }

    $server = [SkyleFakeHttpServer]::new(204, 0)
    try {
        $ms = Invoke-Hook -Modo direto -Config $config -Port $server.Port -WithoutToken
        Assert-True (-not $server.HasRequest) 'O hook enviou uma chamada sem token.'
        Report-Case 'Token ausente (sem requisição)' $ms
    }
    finally { $server.Dispose() }

    $outroAgente = Join-Path $config.Perfil 'outro.json'
    $argsOutro = @($config.Claude.args)
    $argsOutro[$argsOutro.Count - 1] = 'outro'
    [System.IO.File]::WriteAllText($outroAgente, (@{ command = $config.Claude.command; args = $argsOutro } | ConvertTo-Json -Compress), $utf8)
    $server = [SkyleFakeHttpServer]::new(204, 0)
    try {
        $ms = Invoke-Hook -Modo direto -Config $config -Port $server.Port -ArquivoConfig $outroAgente
        Assert-True (-not $server.HasRequest) 'O hook enviou uma chamada para um agente inválido.'
        Report-Case 'Agente inválido (sem requisição)' $ms
    }
    finally { $server.Dispose() }

    $server = [SkyleFakeHttpServer]::new(204, 0)
    try {
        $ms = Invoke-Hook -Modo direto -Config $config -Port 65536
        Assert-True (-not $server.HasRequest) 'O hook enviou uma chamada para uma porta inválida.'
        Report-Case 'Porta acima do limite (sem requisição)' $ms
    }
    finally { $server.Dispose() }

    $reservation = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
    $reservation.Start()
    $closedPort = ([System.Net.IPEndPoint]$reservation.LocalEndpoint).Port
    $reservation.Stop()
    $ms = Invoke-Hook -Modo direto -Config $config -Port $closedPort
    Assert-True ($ms -lt 1000) "Com o servidor desligado o hook levou $ms ms; o limite é 1 s."
    Report-Case 'Servidor desligado' $ms

    $scriptsDepois = @(Get-ChildItem -LiteralPath $PSScriptRoot -Force | ForEach-Object { $_.Name }) -join '|'
    Assert-True ($scriptsDepois -ceq $scriptsAntes) 'Surgiram arquivos na pasta scripts durante os testes.'
}
finally {
    Remove-TestDirectories
}

$diretos = @($tempos | Where-Object { $_.Caso -notmatch 'bash|cmd|powershell|Codex' } | ForEach-Object { $_.Ms } | Sort-Object)
if ($diretos.Count -gt 0) {
    Write-Output ('Tempo como o Claude Code executa: mediana {0} ms, máximo {1} ms ({2} execuções).' -f $diretos[[int][math]::Floor(($diretos.Count - 1) / 2)], $diretos[-1], $diretos.Count)
}
Write-Output ("Concluído: $checks cenários passaram.")
