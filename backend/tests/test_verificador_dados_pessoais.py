# SPDX-License-Identifier: AGPL-3.0-or-later
"""A barreira de privacidade falha quando um termo local volta ao conteúdo."""

from pathlib import Path
import runpy
from types import SimpleNamespace


def test_verificador_detecta_termo_sem_expor_conteudo(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[2] / 'scripts/verificar-dados-pessoais.py'
    verificar = runpy.run_path(str(script))['verificar']
    (tmp_path / 'exemplo.txt').write_text('texto com SEGREDO_FICTICIO', encoding='utf-8')
    (tmp_path / 'relatorio-novo.md').write_text('SEGREDO_FICTICIO', encoding='utf-8')
    monkeypatch.setattr('subprocess.run', lambda *args, **kwargs: SimpleNamespace(
        stdout=b'exemplo.txt\0relatorio-novo.md\0docs/RELATORIO-FASE7.md\0',
    ))
    assert verificar(tmp_path, ['segredo_ficticio']) == ['exemplo.txt:1', 'relatorio-novo.md:1']
    assert verificar(tmp_path, ['outra-expressao']) == []


def test_integracoes_geradas_sao_ignoradas_com_aviso(tmp_path, monkeypatch, capsys):
    script = Path(__file__).resolve().parents[2] / 'scripts/verificar-dados-pessoais.py'
    verificar = runpy.run_path(str(script))['verificar']
    gerados = ['.codex/config.toml', '.codex/hooks.json', '.ai-memory.toml']
    for nome in gerados:
        caminho = tmp_path / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text('SEGREDO_FICTICIO', encoding='utf-8')
    semelhante = tmp_path / '.codex/config.toml.example'
    semelhante.write_text('SEGREDO_FICTICIO', encoding='utf-8')
    arquivos = gerados + ['.codex/config.toml.example']
    monkeypatch.setattr('subprocess.run', lambda *args, **kwargs: SimpleNamespace(
        stdout=('\0'.join(arquivos) + '\0').encode(),
    ))
    assert verificar(tmp_path, ['segredo_ficticio']) == ['.codex/config.toml.example:1']
    avisos = capsys.readouterr().out
    assert avisos.count('Aviso:') == 3
    assert all(nome in avisos for nome in gerados)
    assert 'SEGREDO_FICTICIO' not in avisos


def test_nome_do_titular_so_vale_nos_avisos_de_copyright(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[2] / 'scripts/verificar-dados-pessoais.py'
    verificar = runpy.run_path(str(script))['verificar']
    (tmp_path / 'LICENSE').write_text('Copyright (C) 2026 Pessoa Ficticia\n', encoding='utf-8')
    (tmp_path / 'TRADEMARKS.md').write_text('A marca é de Pessoa Ficticia.\n', encoding='utf-8')
    (tmp_path / 'codigo.py').write_text('autor = "Pessoa Ficticia"\n', encoding='utf-8')
    (tmp_path / 'README.md').write_text('pessoa@exemplo; Ficticia sozinho\n', encoding='utf-8')
    monkeypatch.setattr('subprocess.run', lambda *args, **kwargs: SimpleNamespace(
        stdout=b'LICENSE\0TRADEMARKS.md\0codigo.py\0README.md\0',
    ))
    # O nome completo some só nos arquivos de copyright; partes soltas continuam proibidas.
    assert verificar(tmp_path, ['ficticia']) == ['README.md:1', 'codigo.py:1']


def test_endereco_do_repositorio_oficial_vale_em_qualquer_arquivo(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[2] / 'scripts/verificar-dados-pessoais.py'
    verificar = runpy.run_path(str(script))['verificar']
    backend = tmp_path / 'backend/skyle'
    backend.mkdir(parents=True)
    oficial = 'REPOSITORIO_OFICIAL = "pessoa-ficticia/skyle"\n'
    (backend / 'atualizacao.py').write_text(oficial, encoding='utf-8')
    (tmp_path / 'README.md').write_text('github.com/pessoa-ficticia/skyle\n', encoding='utf-8')
    (tmp_path / 'outro.md').write_text('pessoa-ficticia sozinho\n', encoding='utf-8')
    monkeypatch.setattr('subprocess.run', lambda *args, **kwargs: SimpleNamespace(
        stdout=b'backend/skyle/atualizacao.py\0README.md\0outro.md\0',
    ))
    assert verificar(tmp_path, ['ficticia']) == ['outro.md:1']
