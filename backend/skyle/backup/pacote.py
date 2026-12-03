# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pacote de backup: banco (VACUUM INTO + integrity_check), anexos e manifest.json.

Formato 1 (documentado em docs/guia/backup.md):

- pacote aberto: um .zip com `manifest.json`, `skyle.db` e `anexos/...`;
- pacote criptografado: um .zip com `manifest.json` (só o necessário para abrir: formato,
  data, modo de segredos e os parâmetros da chave) e `pacote.bin`, que é o pacote aberto
  inteiro cifrado com AES-256-GCM, chave derivada da senha por scrypt.

O nome do arquivo traz a data em UTC e o motivo: `skyle-20261020T120301Z-manual.zip`.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

FORMATO = "skyle-backup"
VERSAO_FORMATO = 1
MANIFESTO = "manifest.json"
BANCO = "skyle.db"
PASTA_ANEXOS = "anexos"
CIFRADO = "pacote.bin"

# scrypt: parâmetros recomendados para chaves de arquivos (n = 2^15, r = 8, p = 1).
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1

_NOME = re.compile(r"^skyle-(\d{8}T\d{6}Z)-([a-z-]{3,40})\.zip$")
# Nome de um anexo dentro do pacote: letras, números, ponto, hífen e sublinhado.
_NOME_ANEXO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
# Nomes que o Windows trata como dispositivos (CON, NUL, COM1...), com ou sem extensão.
_RESERVADOS_WINDOWS = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.IGNORECASE)
# Limites de um pacote vindo de fora (zip bomb): arquivos, tamanho de cada um e do total.
MAXIMO_ARQUIVOS = 200_000
MAXIMO_ARQUIVO = 1024 * 1024 * 1024
MAXIMO_TOTAL = 4 * 1024 * 1024 * 1024
MAXIMO_MANIFESTO = 64 * 1024 * 1024

# Chaves da tabela config que são segredos. O token do Skyle e os tokens do GitHub e do
# GitLab seguem o modo escolhido; a senha do backup e os dados locais do backup nunca
# entram no pacote (são desta máquina).
# Nome da chave, não o segredo.
CHAVE_TOKEN = "token"  # nosec B105
SEGREDOS_GIT = ("integracao.github.token", "integracao.gitlab.token")
PREFIXO_LOCAL = "backup."

TABELAS_CONTADAS = ("workspace", "projeto", "card", "evento")


class ModoSegredos(StrEnum):
    """O que fazer com os segredos no pacote."""

    EXCLUIR = "excluir"
    CRIPTOGRAFAR = "criptografar"
    INCLUIR = "incluir"


class ErroPacote(Exception):
    """Pacote inválido, corrompido, de outra versão ou com a senha errada; mensagem de uma linha."""


@dataclass(frozen=True)
class InfoPacote:
    """O que dá para saber de um pacote sem abri-lo inteiro."""

    nome: str
    criado_em: datetime
    motivo: str
    tamanho: int


@dataclass
class Conteudo:
    """Pacote aberto e conferido: manifesto, banco e anexos em memória."""

    manifesto: dict
    banco: bytes
    anexos: dict[str, bytes] = field(default_factory=dict)


def nome_do_pacote(quando: datetime, motivo: str) -> str:
    """`skyle-20261020T120301Z-manual.zip`."""
    return f"skyle-{quando.astimezone(UTC):%Y%m%dT%H%M%SZ}-{motivo}.zip"


def ler_nome(caminho: Path) -> InfoPacote | None:
    """Data e motivo pelo nome; None se não for um pacote do Skyle."""
    achado = _NOME.match(caminho.name)
    if achado is None:
        return None
    criado = datetime.strptime(achado.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    try:
        tamanho = caminho.stat().st_size
    except OSError:
        return None
    return InfoPacote(nome=caminho.name, criado_em=criado, motivo=achado.group(2), tamanho=tamanho)


def nome_valido(nome: str) -> bool:
    """Só nomes de pacote do Skyle (protege as rotas de download e restauração)."""
    return _NOME.match(nome) is not None


def _sha256(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


# ---------- Cópia do banco ----------


def copiar_banco(origem: Path, destino: Path) -> None:
    """Cópia consistente com `VACUUM INTO`, mesmo com escritas acontecendo.

    O SQLite faz a cópia dentro de uma transação de leitura: o arquivo novo é um retrato
    de um instante, sem páginas livres.
    """
    conexao = sqlite3.connect(origem, timeout=30)
    try:
        conexao.execute("VACUUM INTO ?", (str(destino),))
    finally:
        conexao.close()


def integridade(arquivo: Path) -> str:
    """Resultado do `PRAGMA integrity_check` ("ok" quando está tudo certo)."""
    try:
        conexao = sqlite3.connect(f"file:{arquivo.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as erro:
        return f"não abre: {erro}"
    try:
        linhas = conexao.execute("PRAGMA integrity_check").fetchall()
    except sqlite3.DatabaseError as erro:
        return f"não abre: {erro}"
    finally:
        conexao.close()
    return "; ".join(str(linha[0]) for linha in linhas[:5])


def revisao_do_schema(arquivo: Path) -> str | None:
    """Revisão do Alembic gravada no banco."""
    conexao = sqlite3.connect(f"file:{arquivo.as_posix()}?mode=ro", uri=True)
    try:
        linha = conexao.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.DatabaseError:
        return None
    finally:
        conexao.close()
    return linha[0] if linha else None


def contagens(arquivo: Path) -> dict[str, int]:
    """Contagens principais, para conferir a ida e a volta."""
    conexao = sqlite3.connect(f"file:{arquivo.as_posix()}?mode=ro", uri=True)
    try:
        resultado = {}
        for tabela in TABELAS_CONTADAS:
            try:
                # Nome da tabela vem da tupla fixa acima, nunca de quem chama.
                linha = conexao.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()  # nosec B608
            except sqlite3.DatabaseError:
                continue
            resultado[tabela] = int(linha[0])
        return resultado
    finally:
        conexao.close()


def _limpar_segredos(arquivo: Path, modo: ModoSegredos) -> None:
    """Tira da cópia o que não pode ir no pacote e reescreve o arquivo (VACUUM).

    O VACUUM apaga também as páginas livres, onde o valor antigo continuaria legível.
    """
    conexao = sqlite3.connect(arquivo)
    try:
        conexao.execute("DELETE FROM config WHERE chave LIKE ?", (PREFIXO_LOCAL + "%",))
        if modo == ModoSegredos.EXCLUIR:
            conexao.execute(
                "DELETE FROM config WHERE chave IN (?, ?, ?)", (CHAVE_TOKEN, *SEGREDOS_GIT)
            )
        conexao.commit()
        conexao.execute("VACUUM")
    finally:
        conexao.close()


# ---------- Criação ----------


@dataclass(frozen=True)
class ParametrosPacote:
    """O que muda de um pacote para outro."""

    versao_skyle: str
    motivo: str
    modo: ModoSegredos
    senha: str | None = None
    # Pastas deste Skyle, só como sugestão para quem importar ou restaurar (#124).
    pastas: dict[str, str] | None = None


def criar_pacote(
    banco: Path, anexos: Path, destino: Path, parametros: ParametrosPacote
) -> tuple[Path, dict]:
    """Gera o pacote em `destino` (pasta) e devolve o arquivo e o manifesto.

    O arquivo é escrito com nome temporário e renomeado no fim: um pacote com o nome
    final está sempre completo.
    """
    if parametros.modo == ModoSegredos.CRIPTOGRAFAR and not parametros.senha:
        raise ErroPacote("o modo criptografado precisa de uma senha")
    if not banco.is_file():
        raise ErroPacote(f"banco não encontrado em {banco.as_posix()}")
    destino.mkdir(parents=True, exist_ok=True)
    quando = datetime.now(UTC)
    with tempfile.TemporaryDirectory(prefix="skyle-backup-", dir=destino) as temporaria:
        copia = Path(temporaria) / BANCO
        copiar_banco(banco, copia)
        _limpar_segredos(copia, parametros.modo)
        resultado = integridade(copia)
        if resultado != "ok":
            raise ErroPacote(f"a cópia do banco não passou no integrity_check: {resultado}")
        dados_banco = copia.read_bytes()
        arquivos_anexos = _ler_anexos(anexos)
        manifesto = {
            "formato": FORMATO,
            "versao_formato": VERSAO_FORMATO,
            "versao_skyle": parametros.versao_skyle,
            "schema": revisao_do_schema(copia),
            "criado_em": quando.isoformat(timespec="seconds"),
            "motivo": parametros.motivo,
            "segredos": parametros.modo.value,
            "contagens": contagens(copia) | {"anexos": len(arquivos_anexos)},
            **({"pastas_sugeridas": dict(parametros.pastas)} if parametros.pastas else {}),
            "arquivos": [
                {"caminho": BANCO, "tamanho": len(dados_banco), "sha256": _sha256(dados_banco)}
            ]
            + [
                {"caminho": nome, "tamanho": len(dados), "sha256": _sha256(dados)}
                for nome, dados in sorted(arquivos_anexos.items())
            ],
        }
        aberto = _zip_aberto(manifesto, dados_banco, arquivos_anexos)
        final = destino / nome_do_pacote(quando, parametros.motivo)
        parcial = Path(temporaria) / (final.name + ".parcial")
        if parametros.modo == ModoSegredos.CRIPTOGRAFAR:
            parcial.write_bytes(_cifrar(aberto, manifesto, parametros.senha or ""))
        else:
            parcial.write_bytes(aberto)
        os.replace(parcial, final)
    return final, manifesto


def _ler_anexos(pasta: Path) -> dict[str, bytes]:
    if not pasta.is_dir():
        return {}
    return {
        f"{PASTA_ANEXOS}/{arquivo.name}": arquivo.read_bytes()
        for arquivo in sorted(pasta.iterdir())
        if arquivo.is_file()
    }


def _zip_aberto(manifesto: dict, banco: bytes, anexos: dict[str, bytes]) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", compression=zipfile.ZIP_DEFLATED) as pacote:
        pacote.writestr(MANIFESTO, json.dumps(manifesto, ensure_ascii=False, indent=2))
        pacote.writestr(BANCO, banco)
        for nome, dados in anexos.items():
            # Imagens já vêm comprimidas.
            pacote.writestr(nome, dados, compress_type=zipfile.ZIP_STORED)
    return memoria.getvalue()


def _chave(senha: str, sal: bytes) -> bytes:
    return Scrypt(salt=sal, length=32, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P).derive(senha.encode())


def _cabecalho_cifrado(manifesto: dict, sal: bytes, nonce: bytes) -> dict:
    return {
        "formato": FORMATO,
        "versao_formato": VERSAO_FORMATO,
        "versao_skyle": manifesto["versao_skyle"],
        "criado_em": manifesto["criado_em"],
        "motivo": manifesto["motivo"],
        "segredos": ModoSegredos.CRIPTOGRAFAR.value,
        "criptografia": {
            "algoritmo": "AES-256-GCM",
            "kdf": "scrypt",
            "n": SCRYPT_N,
            "r": SCRYPT_R,
            "p": SCRYPT_P,
            "sal": sal.hex(),
            "nonce": nonce.hex(),
        },
    }


def _cifrar(aberto: bytes, manifesto: dict, senha: str) -> bytes:
    sal = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    cabecalho = json.dumps(_cabecalho_cifrado(manifesto, sal, nonce), ensure_ascii=False, indent=2)
    # O cabeçalho entra como dado autenticado: mexer nele invalida o pacote.
    cifrado = AESGCM(_chave(senha, sal)).encrypt(nonce, aberto, cabecalho.encode())
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", compression=zipfile.ZIP_STORED) as pacote:
        pacote.writestr(MANIFESTO, cabecalho)
        pacote.writestr(CIFRADO, cifrado)
    return memoria.getvalue()


# ---------- Leitura ----------


def ler_manifesto(caminho: Path) -> dict:
    """Manifesto visível do pacote (no criptografado, só o cabeçalho)."""
    try:
        with zipfile.ZipFile(caminho) as pacote:
            return _manifesto_valido(json.loads(pacote.read(MANIFESTO)))
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as erro:
        raise ErroPacote(f"pacote ilegível: {_resumo(erro)}") from erro


def _resumo(erro: Exception) -> str:
    return str(erro).splitlines()[0][:120] if str(erro) else type(erro).__name__


def _manifesto_valido(manifesto: object) -> dict:
    if not isinstance(manifesto, dict) or manifesto.get("formato") != FORMATO:
        raise ErroPacote("o arquivo não é um pacote de backup do Skyle")
    versao = manifesto.get("versao_formato")
    if not isinstance(versao, int):
        raise ErroPacote("manifesto sem versão de formato")
    if versao > VERSAO_FORMATO:
        raise ErroPacote(
            f"pacote no formato {versao}, mais novo que o deste Skyle ({VERSAO_FORMATO}); "
            "atualize o Skyle antes de restaurar"
        )
    return manifesto


def abrir_pacote(caminho: Path, senha: str | None = None) -> Conteudo:
    """Abre e confere o pacote: manifesto, senha e sha256 de cada arquivo."""
    try:
        bruto = caminho.read_bytes()
    except OSError as erro:
        raise ErroPacote(f"não deu para ler o pacote: {_resumo(erro)}") from erro
    return abrir_bytes(bruto, senha)


def abrir_bytes(bruto: bytes, senha: str | None = None) -> Conteudo:
    """Mesma conferência de `abrir_pacote`, a partir dos bytes."""
    try:
        with zipfile.ZipFile(io.BytesIO(bruto)) as pacote:
            manifesto = _ler_manifesto_zip(pacote)
            if manifesto.get("segredos") == ModoSegredos.CRIPTOGRAFAR.value:
                _conferir_tamanhos(pacote)
                aberto = _decifrar(pacote.read(CIFRADO), pacote.read(MANIFESTO), manifesto, senha)
                with zipfile.ZipFile(io.BytesIO(aberto)) as interno:
                    interno_manifesto = _ler_manifesto_zip(interno)
                    return _conferir(interno, interno_manifesto)
            return _conferir(pacote, manifesto)
    except (zipfile.BadZipFile, KeyError, ValueError, zipfile.LargeZipFile,
            NotImplementedError, EOFError, OSError) as erro:
        raise ErroPacote(f"pacote corrompido: {_resumo(erro)}") from erro


def _decifrar(cifrado: bytes, cabecalho: bytes, manifesto: dict, senha: str | None) -> bytes:
    if not senha:
        raise ErroPacote("pacote criptografado: informe a senha")
    parametros = manifesto.get("criptografia") or {}
    if parametros.get("algoritmo") != "AES-256-GCM" or parametros.get("kdf") != "scrypt":
        raise ErroPacote("criptografia do pacote não reconhecida")
    try:
        sal = bytes.fromhex(parametros["sal"])
        nonce = bytes.fromhex(parametros["nonce"])
        chave = Scrypt(
            salt=sal,
            length=32,
            n=int(parametros["n"]),
            r=int(parametros["r"]),
            p=int(parametros["p"]),
        ).derive(senha.encode())
        return AESGCM(chave).decrypt(nonce, cifrado, cabecalho)
    except InvalidTag as erro:
        raise ErroPacote("senha errada ou pacote corrompido") from erro
    except (KeyError, ValueError, TypeError) as erro:
        raise ErroPacote("parâmetros de criptografia inválidos") from erro


def _conferir_tamanhos(pacote: zipfile.ZipFile) -> None:
    """Recusa, antes de descompactar, um pacote com arquivos demais ou grandes demais."""
    infos = pacote.infolist()
    if len(infos) > MAXIMO_ARQUIVOS:
        raise ErroPacote(f"pacote com arquivos demais ({len(infos)})")
    total = 0
    for info in infos:
        if info.file_size > MAXIMO_ARQUIVO:
            raise ErroPacote(f"arquivo grande demais no pacote: {info.filename[:80]}")
        total += info.file_size
    if total > MAXIMO_TOTAL:
        raise ErroPacote("pacote grande demais depois de descompactado")


def _ler_manifesto_zip(pacote: zipfile.ZipFile) -> dict:
    if pacote.getinfo(MANIFESTO).file_size > MAXIMO_MANIFESTO:
        raise ErroPacote("manifesto grande demais")
    return _manifesto_valido(json.loads(pacote.read(MANIFESTO)))


def _conferir(pacote: zipfile.ZipFile, manifesto: dict) -> Conteudo:
    lista = manifesto.get("arquivos")
    if not isinstance(lista, list) or not lista:
        raise ErroPacote("manifesto sem a lista de arquivos")
    _conferir_tamanhos(pacote)
    banco = None
    anexos: dict[str, bytes] = {}
    for item in lista:
        if not isinstance(item, dict):
            raise ErroPacote("item inválido na lista de arquivos do manifesto")
        caminho = str(item.get("caminho", ""))
        if caminho != BANCO and not _anexo_seguro(caminho):
            raise ErroPacote(f"caminho inválido no manifesto: {caminho[:120]!r}")
        try:
            dados = pacote.read(caminho)
        except KeyError as erro:
            raise ErroPacote(f"arquivo do manifesto ausente: {caminho}") from erro
        if _sha256(dados) != item.get("sha256"):
            raise ErroPacote(f"sha256 não confere: {caminho}")
        if caminho == BANCO:
            banco = dados
        else:
            anexos[caminho] = dados
    if banco is None:
        raise ErroPacote("pacote sem o banco")
    return Conteudo(manifesto=manifesto, banco=banco, anexos=anexos)


def _anexo_seguro(caminho: str) -> bool:
    """`anexos/<arquivo>`, sem subpastas, `..`, caminho absoluto, unidade, barra invertida,
    caractere de controle nem nome reservado do Windows (o pacote pode vir de fora)."""
    partes = caminho.split("/")
    return (
        len(partes) == 2
        and partes[0] == PASTA_ANEXOS
        and _NOME_ANEXO.fullmatch(partes[1]) is not None
        and not partes[1].endswith(".")
        and _RESERVADOS_WINDOWS.match(partes[1]) is None
    )
