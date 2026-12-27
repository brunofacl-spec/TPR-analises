"""Definição única de ligações do Sul."""
from __future__ import annotations

# Parte da região antes da barra: 'OCS/Lisboa' → 'OCS'. Inclui OCS/Lisboa.
# SCR, SEX, SIB e SBC são os códigos TP/RE da execução.
SUL_PREFIXOS = {"OCS", "SCR", "SEX", "SIB", "OLX", "SBC", "CO ALG", "CO EV", "CO BEN",
                "CO PAL", "CO RIO", "CO PIN"}


def e_sul(regiao) -> bool:
    return str(regiao or "").split("/")[0].strip().upper() in SUL_PREFIXOS
