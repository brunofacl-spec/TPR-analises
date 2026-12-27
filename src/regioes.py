"""Definição única de ligações do Sul."""
from __future__ import annotations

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
