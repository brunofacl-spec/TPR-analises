"""Aritmética de horas: passagem da meia-noite e divisão em trajetos."""
from __future__ import annotations

from typing import Iterator, Optional

DIA = 1440

# Um intervalo de horas acima disto é lido como hora a andar para trás, e não
# como passagem da meia-noite. A maior pausa legítima da rede é 13h50.
MAX_INTERVALO = 14 * 60

def no_dia(v: Optional[int]) -> Optional[int]:
    return None if v is None else int(v) % DIA


def intervalo(de: int, ate: int) -> int:
    """Minutos de 'de' até 'ate' no relógio; negativo se a hora anda para trás."""
    d = (ate - de) % DIA
    return d - DIA if d > MAX_INTERVALO else d


def trajetos(stops: list[dict]) -> Iterator[list[dict]]:
    """Divide as paragens em trajetos (N.ºPar volta a 1)."""
    atual: list[dict] = []
    for s in stops:
        if atual and s.get("n_par") == 1:
            yield atual
            atual = []
        atual.append(s)
    if atual:
        yield atual


def absolutos(stops: list[dict]) -> list[tuple[Optional[int], Optional[int]]]:
    """Horas em minutos desde as 00:00 do dia de início, que é o
    dia da chegada à origem (assim confirmado na execução)."""
    out, rel = [], None
    for s in stops:
        par = []
        for h in (no_dia(s["hpc"]), no_dia(s["hpp"])):
            if h is None:
                par.append(None)
                continue
            rel = h if rel is None else rel + intervalo(rel % DIA, h)
            par.append(rel)
        out.append(tuple(par))
    return out
