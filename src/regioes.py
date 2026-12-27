"""Definição única de ligações do Sul."""
from __future__ import annotations

# Parte da região antes da barra: 'OCS/Lisboa' → 'OCS'. Inclui OCS/Lisboa.
SUL_PREFIXOS = {"OCS", "SCR", "SEX", "SIB", "OLX", "CO ALG", "CO EV", "CO BEN", "CO PAL"}


def e_sul(regiao) -> bool:
    return str(regiao or "").split("/")[0].strip().upper() in SUL_PREFIXOS
