# SPDX-License-Identifier: AGPL-3.0-or-later
"""`skyle backup` e `skyle restaurar <arquivo>`: para quando a interface não abre.

Os dois trabalham direto na pasta de dados (SKYLE_DATA_DIR), sem passar pela API.
O backup funciona com o servidor no ar; a restauração exige o servidor parado.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from pathlib import Path

import typer
from sqlmodel import Session

from skyle.backup import restaurar as restauracao
from skyle.backup.destino import destino_padrao
from skyle.backup.pacote import ErroPacote, ModoSegredos, abrir_pacote, ler_manifesto
from skyle.backup.servico import Backup
from skyle.config import Ambiente
from skyle.db import criar_engine
from skyle.models import Ator
from skyle.servicos import registrar_evento

SERVIDOR_PADRAO = "http://127.0.0.1:8420"


def _servico(ambiente: Ambiente) -> Backup:
    engine = criar_engine(ambiente)
    destino = destino_padrao(ambiente.data_dir, ambiente.backup_dir, ambiente.backup_host)
    return Backup(engine, ambiente.data_dir, destino)


def _sair(mensagem: str) -> None:
    typer.secho(f"erro: {mensagem}", fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


def _no_ar(servidor: str) -> bool:
    if not servidor.startswith(("http://", "https://")):
        return False
    try:
        with urllib.request.urlopen(servidor.rstrip("/") + "/health", timeout=2):  # nosec B310
            return True
    except (urllib.error.URLError, OSError):
        return False


def _tamanho(bytes_: int) -> str:
    return f"{bytes_ / 1024 / 1024:.1f} MB" if bytes_ >= 1024 * 1024 else f"{bytes_ / 1024:.0f} KB"


def backup() -> None:
    """Faz um pacote agora, com o modo de segredos das configurações."""
    ambiente = Ambiente.carregar()
    if not ambiente.db_path.is_file():
        _sair(f"banco não encontrado em {ambiente.db_path}")
    servico = _servico(ambiente)
    try:
        arquivo, manifesto = servico.fazer("manual")
    except ErroPacote as erro:
        _sair(str(erro))
    finally:
        servico.engine.dispose()
    tamanho = _tamanho(arquivo.stat().st_size)
    typer.echo(f"ok {arquivo} · {tamanho} · segredos: {manifesto['segredos']}")


def restaurar(
    arquivo: Path = typer.Argument(..., help="Pacote .zip do backup."),
    senha: str | None = typer.Option(
        None, envvar="SKYLE_SENHA_BACKUP", help="Senha do pacote criptografado."
    ),
    servidor: str = typer.Option(
        SERVIDOR_PADRAO, envvar="SKYLE_URL", help="Endereço do Skyle, para conferir se está parado."
    ),
) -> None:
    """Restaura um pacote. Antes de trocar, faz um backup do estado atual."""
    if _no_ar(servidor):
        _sair(f"o Skyle está no ar em {servidor}; pare o servidor ou restaure pela interface")
    ambiente = Ambiente.carregar()
    try:
        if ler_manifesto(arquivo).get("segredos") == ModoSegredos.CRIPTOGRAFAR.value and not senha:
            senha = typer.prompt("Senha do pacote", hide_input=True)
        conteudo = abrir_pacote(arquivo, senha)
        ambiente.data_dir.mkdir(parents=True, exist_ok=True)
        servico = _servico(ambiente)
        preparado = restauracao.preparar(
            ambiente.data_dir, conteudo, restauracao.ler_config_local(ambiente.db_path)
        )
        anterior = None
        try:
            if ambiente.db_path.is_file():
                anterior, _ = servico.fazer("antes-de-restaurar")
        except ErroPacote:
            restauracao.descartar(preparado)
            raise
        servico.engine.dispose()
        restauracao.trocar(ambiente.data_dir, preparado)
        with Session(servico.engine) as sessao:
            texto = f"Backup restaurado: {arquivo.name}"
            registrar_evento(sessao, Ator.VOCE, "backup_restaurado", texto)
            sessao.commit()
        servico.engine.dispose()
    except ErroPacote as erro:
        _sair(str(erro))
    contagens = conteudo.manifesto.get("contagens", {})
    resumo = ", ".join(f"{chave} {valor}" for chave, valor in contagens.items())
    typer.echo(f"ok restaurado {arquivo.name} · {resumo}")
    if preparado.migrado:
        typer.echo(f"  schema {preparado.schema_do_pacote} migrado para o atual")
    if anterior is not None:
        typer.echo(f"  estado anterior salvo em {anterior}")
