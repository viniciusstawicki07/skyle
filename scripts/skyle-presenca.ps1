<#
  Hook de presença do Skyle (Windows).

  Chamada esperada, sem shell no meio:
    powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File <este arquivo> claude|codex|antigravity [evento]

  Lê o stdin inteiro como bytes e o envia, sem interpretar, como corpo de um POST para
  http://127.0.0.1:<porta>/api/presenca/<agente>. O conteúdo nunca vira linha de comando.
  O token vem de SKYLE_TOKEN e a porta de SKYLE_PRESENCA_PORTA (padrão 8420).
  Sempre termina com exit 0 e não escreve nada em stderr. Em stdout, só o Antigravity
  recebe uma resposta fixa (veja abaixo); Claude Code e Codex, nada.

  O POST é escrito direto no socket: o HttpWebRequest e o Invoke-WebRequest custam
  cerca de 400 ms a mais na partida, e o hook roda a cada evento do agente.
#>
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$conexao = $null
try {
    $agente = ''
    if ($args.Count -ge 1) { $agente = ([string]$args[0]).ToLowerInvariant() }
    if ($agente -ne 'claude' -and $agente -ne 'codex' -and $agente -ne 'antigravity') { exit 0 }
    # O Antigravity lê a resposta do hook em stdout: o PreToolUse e o Stop pedem `decision`.
    # "allow" devolve a decisão à política padrão; nada é aprovado nem bloqueado aqui.
    # O evento vem da configuração (segundo argumento), nunca do stdin.
    if ($agente -eq 'antigravity') {
        $evento = ''
        if ($args.Count -ge 2) { $evento = [string]$args[1] }
        if ($evento -ceq 'PreToolUse' -or $evento -ceq 'Stop') { [Console]::Out.WriteLine('{"decision":"allow"}') }
        else { [Console]::Out.WriteLine('{}') }
        [Console]::Out.Flush()
    }

    $token = $env:SKYLE_TOKEN
    if ([string]::IsNullOrEmpty($token) -or $token -notmatch '^[\x21-\x7E]+$') { exit 0 }

    $porta = 8420
    $portaTexto = $env:SKYLE_PRESENCA_PORTA
    if (-not [string]::IsNullOrEmpty($portaTexto)) {
        if ($portaTexto -notmatch '^[0-9]{1,5}$') { exit 0 }
        $porta = [int]$portaTexto
        if ($porta -lt 1 -or $porta -gt 65535) { exit 0 }
    }

    $entrada = [Console]::OpenStandardInput()
    $memoria = New-Object System.IO.MemoryStream
    $entrada.CopyTo($memoria)
    $corpo = $memoria.ToArray()

    $conexao = New-Object System.Net.Sockets.Socket(
        [System.Net.Sockets.AddressFamily]::InterNetwork,
        [System.Net.Sockets.SocketType]::Stream,
        [System.Net.Sockets.ProtocolType]::Tcp)
    # No Windows, uma porta fechada em 127.0.0.1 demora ~1 s para recusar; 150 ms bastam.
    $tentativa = $conexao.BeginConnect([System.Net.IPAddress]::Loopback, $porta, $null, $null)
    if (-not $tentativa.AsyncWaitHandle.WaitOne(150)) { exit 0 }
    $conexao.EndConnect($tentativa)
    $conexao.SendTimeout = 300
    $conexao.ReceiveTimeout = 300

    $cabecalho = "POST /api/presenca/$agente HTTP/1.1`r`n" +
        "Host: 127.0.0.1:$porta`r`n" +
        "Authorization: Bearer $token`r`n" +
        "Content-Type: application/json`r`n" +
        "Content-Length: $($corpo.Length)`r`n" +
        "Connection: close`r`n`r`n"
    [void]$conexao.Send([System.Text.Encoding]::ASCII.GetBytes($cabecalho))
    if ($corpo.Length -gt 0) { [void]$conexao.Send($corpo) }
    $resposta = New-Object byte[] 64
    [void]$conexao.Receive($resposta)
}
catch { }
finally {
    if ($null -ne $conexao) { try { $conexao.Close() } catch { } }
}
exit 0
