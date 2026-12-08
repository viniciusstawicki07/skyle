# SPDX-License-Identifier: AGPL-3.0-or-later
"""Como commits e CHANGELOGs citam os cards de um projeto.

Sem prefixo, a citação é `#24`, como sempre foi. Com um prefixo no projeto (por exemplo
`SK`), a citação passa a ser `SK-24` e o `#24` deixa de contar: num repositório público,
`#N` é a issue ou o pull request N do GitHub, e misturar as duas numerações ligaria
commits e linhas do CHANGELOG ao card errado.
"""

from __future__ import annotations

from functools import lru_cache
import re

# Letra seguida de até nove letras ou dígitos: `SK`, `APP2`.
PADRAO_PREFIXO = r"^[A-Za-z][A-Za-z0-9]{0,9}$"


def normalizar(prefixo: str | None) -> str | None:
    """Prefixo em maiúsculas, ou None quando o projeto usa `#N`."""
    prefixo = (prefixo or "").strip().rstrip("-").upper()
    return prefixo or None


def referencia(prefixo: str | None, numero: int) -> str:
    """Como citar o card: `#24` ou `SK-24`."""
    prefixo = normalizar(prefixo)
    return f"{prefixo}-{numero}" if prefixo else f"#{numero}"


def _uma(prefixo: str | None) -> str:
    """Expressão de uma citação, com o número no grupo `n`."""
    prefixo = normalizar(prefixo)
    if prefixo:
        return rf"{re.escape(prefixo)}-(?P<n>\d{{1,9}})"
    return r"#(?P<n>\d{1,9})"


@lru_cache(maxsize=64)
def citacao(prefixo: str | None) -> re.Pattern[str]:
    """Citação solta numa mensagem de commit; não pega `a#24`, `xSK-24` nem URLs."""
    return re.compile(r"(?:^|(?<=[\s(\[{,;:]))" + _uma(prefixo) + r"\b", re.IGNORECASE)


def _item_da_lista(prefixo: str | None) -> str:
    """Um item de lista entre parênteses, sem grupo. Com prefixo, `#N` também entra na lista
    (`(#12, SK-24)` cita a issue 12 e o card 24), mas só `SK-N` conta como card."""
    uma = _uma(prefixo).replace("(?P<n>", "(?:")
    if normalizar(prefixo):
        return rf"(?:{uma}|#\d{{1,9}})"
    return uma


@lru_cache(maxsize=64)
def lista_entre_parenteses(prefixo: str | None) -> re.Pattern[str]:
    """`(#24)`, `(#24, #25)`, `(#12 #13 #14)` ou o mesmo com o prefixo (e `(#12, SK-24)`)."""
    uma = _item_da_lista(prefixo)
    return re.compile(rf"\(({uma}(?:\s*[,\s]\s*{uma})*)\)", re.IGNORECASE)


@lru_cache(maxsize=64)
def lista_no_fim(prefixo: str | None) -> re.Pattern[str]:
    """A mesma lista no fim da linha, para tirá-la do texto mostrado. Com prefixo, só sai a
    lista que cita algum card (`(#12)` sozinho é uma issue e continua no texto)."""
    uma = _item_da_lista(prefixo)
    exige_card = ""
    if prefixo := normalizar(prefixo):
        exige_card = rf"(?=[^)]*{re.escape(prefixo)}-\d)"
    return re.compile(
        rf"\s*\({exige_card}{uma}(?:\s*[,\s]\s*{uma})*\)\s*$", re.IGNORECASE
    )


def numeros(texto: str, prefixo: str | None) -> list[int]:
    """Números citados no texto, sem repetir, na ordem em que aparecem."""
    vistos: dict[int, None] = {}
    for achado in re.finditer(_uma(prefixo), texto, re.IGNORECASE):
        vistos.setdefault(int(achado["n"]), None)
    return list(vistos)
