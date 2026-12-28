"""Definição única de ligações do Sul."""
from __future__ import annotations

import re

# Parte da região antes da barra: 'OCS/Lisboa' → 'OCS'. Inclui OCS/Lisboa.
# SCR, SEX, SIB e SBC são os códigos TP/RE da execução.
SUL_PREFIXOS = {"OCS", "SCR", "SEX", "SIB", "OLX", "SBC", "CO ALG", "CO EV", "CO BEN",
                "CO PAL", "CO RIO", "CO PIN"}


# O CO BENAVENTE conta como Sul, mas na execução vem com o prefixo da Ibéria
SUL_CODIGOS = {"EIB/CBVT"}


def e_sul(regiao) -> bool:
    if str(regiao or "").strip().upper() in SUL_CODIGOS:
        return True
    return str(regiao or "").split("/")[0].strip().upper() in SUL_PREFIXOS


# Valida a viagem o responsável pelo local onde ela acaba, seja qual for o TP/RE.
CENTROS_FIM = {
    "CO S MARL LISBOA": "CO S MARL", "CPL-S": "CPL-S", "CO PAL": "CO PAL", "CO RIO": "CO RIO",
    "CO PIN-FORA": "CO PIN", "CO PIN": "CO PIN", "CLD EV": "CLD EV", "CLD ALG": "CLD ALG",
    "CO ALG": "CO ALG", "CO BENAVENTE": "CO BENAVENTE",
}


POSTOS_SUL = "Postos do Sul"
# Postos pelo código postal: 1xxx, 2xxx (menos 22xx a 24xx, do Centro), 7xxx e 8xxx
_CODIGO_SUL = re.compile(r"(?:CAD )?(?:[178]\d|2[015-9])\d{2}\b")
_OUTROS_SUL = {
    "CPL-S2 MARL (PROV.)", "CO OPL LISBOA", "LOGISLINK-ALVERCA", "OCP ALVERCA",
    "EPA - AEROPORTO LISBOA", "TRC BEJA", "PAT BAIRRO ISAIAS", "COI - FAMÕES", "CL FAMÕES",
    "PAT SANTARÉM", "PAT AE-ÁREA SERVIÇO BP (SANTARÉM)", "CL BENAVENTE", "CONTISYSTEMS",
}


def centro_que_valida(local_fim) -> str:
    """Centro do Sul onde a viagem acaba, POSTOS_SUL se for um posto, ou vazio."""
    local = " ".join(str(local_fim or "").upper().split())
    if local in CENTROS_FIM:
        return CENTROS_FIM[local]
    return POSTOS_SUL if local in _OUTROS_SUL or _CODIGO_SUL.match(local) else ""
