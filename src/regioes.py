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


# Valida a viagem o responsável pelo local onde ela acaba, seja qual for o TP/RE.
CENTROS_FIM = {
    "CO S MARL LISBOA": "CO S MARL", "CPL-S": "CPL-S", "CO PAL": "CO PAL", "CO RIO": "CO RIO",
    "CO PIN-FORA": "CO PIN", "CO PIN": "CO PIN", "CLD EV": "CLD EV", "CLD ALG": "CLD ALG",
    "CO ALG": "CO ALG", "CO BENAVENTE": "CO BENAVENTE",
}


def centro_que_valida(local_fim) -> str:
    """Centro do Sul responsável pelo local de fim; vazio se não for um deles."""
    return CENTROS_FIM.get(" ".join(str(local_fim or "").upper().split()), "")
