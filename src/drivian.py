"""
drivian.py - Geração e preenchimento do ficheiro Drivian.

Regras medidas na execução de dezembro de 2026 (94 930 registos):
  * Uma viagem é carreira + trajeto + hora de início. Cada trajeto recomeça a
    Ordem em 1 e tem a sua própria hora de início.
  * O dia da periodicidade é o da chegada à origem, mesmo que a partida já seja
    depois da meia-noite.
  * Real é a hora da APL ou a da telemetria.
  * Atraso são os minutos completos entre Previsto e Real, com mínimo de 0.
  * A anomalia de atraso marca-se a partir de 10 minutos.
"""
from __future__ import annotations

import datetime
import functools
import io
import re
from typing import Iterable, Optional

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src.horas import absolutos, trajetos
from src.periodicidade import parse_periodicidade

COLUNAS = [
    "Carreira", "Trajeto", "Ponto", "Ligação", "Viatura", "Ocupação",
    "Rede", "C/P", "Dia", "Previsto", "Real", "Atrelado", "Ocupação Atrelados",
    "Atraso", "Anomalia", "Causa", "Responsabilidade", "Designação Paragem",
    "TP/RE", "Ordem", "Real APL", "Real Telemetria", "Obs.", "Transportador",
    "Volume", "Disp/Conc", "início - intermédia", "mesmo dia - passa dia",
    "data de início", "Sub Rede",
]
LIMIAR_ANOMALIA = 10
CANCELADA = "CANCELADA"

# coluna do Drivian → coluna de parse_execution_file; copiadas tal como estão
_COPIAR = {"Viatura": "viatura", "Ocupação": "ocupacao", "Causa": "causa",
           "Responsabilidade": "responsabilidade", "Obs.": "obs"}

_CENTROS = ("marl", "co s ", "co n ", "co pal", "co ben", "co ev", "co alg",
            "cpl-s", "cpl-n", "cdp", "cpls", "cpln")


# ---------------------------------------------------------------------------
# Conversões
# ---------------------------------------------------------------------------

def _vazio(v) -> bool:
    return v is None or (not isinstance(v, str) and pd.isna(v)) or str(v).strip() == ""


def _hora(v) -> Optional[datetime.time]:
    if _vazio(v):
        return None
    if isinstance(v, datetime.datetime):
        return v.time()
    if isinstance(v, datetime.time):
        return v
    m = re.match(r"^\s*(?:\S+\s+)?(\d{1,2}):(\d{2})(?::(\d{2}))?", str(v))
    if not m or int(m[1]) > 23:
        return None
    return datetime.time(int(m[1]), int(m[2]), int(m[3] or 0))


def _data(v) -> Optional[datetime.date]:
    if _vazio(v):
        return None
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    return _data_texto(str(v).strip())


@functools.lru_cache(maxsize=4096)
def _data_texto(s: str) -> Optional[datetime.date]:
    d = pd.to_datetime(s, errors="coerce", dayfirst=not re.match(r"^\d{4}-", s))
    return None if pd.isna(d) else d.date()


def _codigo(v) -> str:
    """Código da carreira ou do trajeto; há códigos com letras (P2P610003)."""
    if _vazio(v):
        return ""
    s = str(v).strip()
    return s[:-2] if re.match(r"^\d+\.0$", s) else s


def _inteiro(v) -> Optional[int]:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _paragem(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip().lower()


def calcular_atraso(previsto, real) -> Optional[int]:
    """Minutos completos de atraso; escolhe o dia do Real mais perto do Previsto."""
    p, r = _hora(previsto), _hora(real)
    if p is None or r is None:
        return None
    seg = (r.hour - p.hour) * 3600 + (r.minute - p.minute) * 60 + r.second - p.second
    seg = (seg + 43200) % 86400 - 43200
    return max(0, seg // 60)


# ---------------------------------------------------------------------------
# Geração a partir do planeamento
# ---------------------------------------------------------------------------

def circula_em(route: dict, dia: datetime.date) -> bool:
    return dia.weekday() in parse_periodicidade(route.get("periodicidade") or "")


def _disp_conc(route: dict) -> str:
    def centro(nome):
        return any(k in (nome or "").lower() for k in _CENTROS)
    stops = route["stops"]
    origem = route.get("origem") or stops[0]["paragem"]
    destino = route.get("destino") or stops[-1]["paragem"]
    return "Dispersão/Desc" if centro(origem) and not centro(destino) else "Concentração/Asc"


def gerar_registos(route: dict, dia: datetime.date, disp_conc: str = "", sub_rede: str = "") -> list[dict]:
    """Registos de chegada e partida de uma carreira que inicia em 'dia'."""
    if not route.get("stops"):
        return []
    volume = re.search(r"\d+", str(route.get("veiculo") or ""))
    comum = {
        "Carreira": route["carreira"],
        "Ligação": route.get("designacao") or "",
        "Viatura": route.get("veiculo") or None,
        "Rede": route.get("rede") or "",
        "TP/RE": route.get("regiao") or "",
        "Transportador": route.get("transportador") or "",
        "Volume": int(volume.group()) if volume else None,
        "Disp/Conc": disp_conc or _disp_conc(route),
        "Sub Rede": sub_rede or route.get("sub_rede") or route.get("rede") or "",
    }
    meia_noite = datetime.datetime.combine(dia, datetime.time())
    horas = iter(absolutos(route["stops"]))
    out = []
    for n, trajeto in enumerate(trajetos(route["stops"]), start=1):
        momentos = [(s, cp, meia_noite + datetime.timedelta(minutes=m))
                    for s in trajeto for cp, m in zip("CP", next(horas)) if m is not None]
        if not momentos:
            continue
        inicio, fim = momentos[0][2].date(), momentos[-1][2].date()
        for ordem, (s, cp, quando) in enumerate(momentos, start=1):
            out.append({**dict.fromkeys(COLUNAS), **comum,
                        "Trajeto": n, "C/P": cp, "Ordem": ordem,
                        "Dia": datetime.datetime.combine(quando.date(), datetime.time()),
                        "Previsto": quando.time(),
                        "Designação Paragem": s["paragem"],
                        "início - intermédia": "início" if ordem == 1 else "intermédia",
                        "mesmo dia - passa dia": "passa dia" if fim > inicio else "mesmo dia",
                        "data de início": datetime.datetime.combine(inicio, datetime.time())})
    return out


# ---------------------------------------------------------------------------
# Cruzamento com a execução, por viagem completa
# ---------------------------------------------------------------------------

def _viagens(linhas: Iterable[dict], car: str, traj: str, ordem: str, dia: str, prev: str) -> list[dict]:
    """Agrupa linhas seguidas em viagens; uma viagem nova começa quando muda a
    carreira ou o trajeto, ou quando a Ordem deixa de crescer."""
    out, ant = [], None
    for l in linhas:
        c, t, o = _codigo(l.get(car)), _codigo(l.get(traj)), _inteiro(l.get(ordem))
        if not c:
            ant = None
            continue
        if ant is None or (c, t) != ant[:2] or (o is not None and ant[2] is not None and o <= ant[2]):
            d, h = _data(l.get(dia)), _hora(l.get(prev))
            out.append({"carreira": c, "trajeto": t or "1", "data": d, "hora": h, "linhas": []})
        out[-1]["linhas"].append(l)
        ant = (c, t, o)
    return out


class Execucao:
    """Índice das viagens realizadas."""

    def __init__(self, exec_df: pd.DataFrame):
        linhas = exec_df.astype(object).where(exec_df.notna(), None).to_dict("records")
        self._exata: dict[tuple, dict] = {}
        self._dia: dict[tuple, list[dict]] = {}
        for v in _viagens(linhas, "carreira", "trajeto", "ordem", "dia", "previsto"):
            v["n_real"] = sum(not _vazio(l.get("real")) for l in v["linhas"])
            chave = (v["carreira"], v["data"], v["hora"])
            # A mesma viagem pode vir do Planeamento (vazia) e do Portal (com reais)
            ant = self._exata.get(chave)
            if ant is None or v["n_real"] > ant["n_real"]:
                self._exata[chave] = v
        for v in self._exata.values():
            self._dia.setdefault((v["carreira"], v["trajeto"], v["data"]), []).append(v)

    def procurar(self, viagem: dict) -> Optional[dict]:
        exata = self._exata.get((viagem["carreira"], viagem["data"], viagem["hora"]))
        if exata:
            return exata
        # Horário alterado: só serve se não houver dúvida sobre qual é a viagem
        mesmas = self._dia.get((viagem["carreira"], viagem["trajeto"], viagem["data"]), [])
        return mesmas[0] if len(mesmas) == 1 else None


def _emparelhar(linhas: list[dict], realizadas: list[dict]) -> list[Optional[dict]]:
    def chave_drv(l):
        return _paragem(l.get("Designação Paragem")), str(l.get("C/P")).strip().upper()

    def chave_exe(l):
        return _paragem(l.get("designacao_paragem")), str(l.get("cp")).strip().upper()

    por_ordem = {_inteiro(l.get("ordem")): l for l in realizadas}
    por_paragem: dict[tuple, list[dict]] = {}
    for l in realizadas:
        por_paragem.setdefault(chave_exe(l), []).append(l)
    out = []
    for l in linhas:
        e = por_ordem.get(_inteiro(l.get("Ordem")))
        if e is None or chave_exe(e) != chave_drv(l):
            mesmas = por_paragem.get(chave_drv(l), [])
            e = mesmas[0] if len(mesmas) == 1 else None
        out.append(e)
    return out


def preencher(registos: list[dict], execucao: Execucao) -> tuple[list[dict], list[dict]]:
    """Preenche os registos com a execução.

    Só escreve em células vazias. Devolve (registos, pendentes); cada pendente
    tem a posição da linha, a coluna por preencher e o motivo.
    """
    registos = [dict(r) for r in registos]
    pendentes: list[dict] = []
    posicao = {id(r): i for i, r in enumerate(registos)}

    def pendente(r, coluna, motivo):
        if _vazio(r.get(coluna)):
            pendentes.append({"linha": posicao[id(r)], "coluna": coluna, "motivo": motivo})

    for v in _viagens(registos, "Carreira", "Trajeto", "Ordem", "Dia", "Previsto"):
        real = execucao.procurar(v)
        pares = _emparelhar(v["linhas"], real["linhas"]) if real else [None] * len(v["linhas"])
        for r, e in zip(v["linhas"], pares):
            if e is not None:
                apl, tel = _hora(e.get("real_apl")), _hora(e.get("real_telemetria"))
                valores = {"Real APL": apl, "Real Telemetria": tel,
                           "Real": _hora(e.get("real")) or apl or tel,
                           **{k: e.get(c) for k, c in _COPIAR.items()}}
                if not _vazio(e.get("anomalia")):
                    valores["Anomalia"] = str(e["anomalia"]).strip()
                for k, x in valores.items():
                    if _vazio(r.get(k)) and not _vazio(x):
                        r[k] = x

            if _vazio(r.get("Real")):
                if r.get("Anomalia") != CANCELADA:
                    pendente(r, "Real", "Viagem sem execução" if real is None else
                             "Paragem não encontrada na viagem" if e is None else "Execução sem hora real")
                    continue
            else:
                atraso = calcular_atraso(r.get("Previsto"), r["Real"])
                if _vazio(r.get("Atraso")):
                    r["Atraso"] = atraso
                if _vazio(r.get("Anomalia")) and atraso is not None and atraso >= LIMIAR_ANOMALIA:
                    r["Anomalia"] = "ATRASO CHEGADA" if str(r.get("C/P")).upper() == "C" else "ATRASO PARTIDA"
            if not _vazio(r.get("Anomalia")):
                pendente(r, "Causa", f"{r['Anomalia']} sem causa")
                pendente(r, "Responsabilidade", f"{r['Anomalia']} sem responsabilidade")
    return registos, pendentes


# ---------------------------------------------------------------------------
# Escrita
# ---------------------------------------------------------------------------

_AMARELO = PatternFill("solid", fgColor="FFFF00")
_CABECALHO = PatternFill("solid", fgColor="DDEBF7")


def _cabecalho(ws, colunas):
    for i, nome in enumerate(colunas, start=1):
        c = ws.cell(1, i, nome)
        c.font, c.fill, c.alignment = Font(bold=True), _CABECALHO, Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = max(12, len(nome) + 2)
    ws.freeze_panes = "A2"


def _celula(v):
    return None if _vazio(v) else v


def para_xlsx(registos: list[dict], pendentes: Iterable[dict] = ()) -> bytes:
    """Escreve os registos; o que falta fica a amarelo e listado em 'Pendentes'."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    _cabecalho(ws, COLUNAS)
    for r in registos:
        ws.append([_celula(r.get(c)) for c in COLUNAS])
    for nome in ("Dia", "data de início"):
        letra = get_column_letter(COLUNAS.index(nome) + 1)
        for c in ws[letra][1:]:
            c.number_format = "dd/mm/yyyy"

    pendentes = list(pendentes)
    if pendentes:
        wp = wb.create_sheet("Pendentes")
        ident = ["Carreira", "Trajeto", "Ligação", "Dia", "C/P", "Previsto", "Real", "Designação Paragem", "Ordem"]
        _cabecalho(wp, ["Linha", *ident, "Por preencher", "Motivo"])
        for p in pendentes:
            ws.cell(p["linha"] + 2, COLUNAS.index(p["coluna"]) + 1).fill = _AMARELO
            r = registos[p["linha"]]
            wp.append([p["linha"] + 2, *(_celula(r.get(c)) for c in ident), p["coluna"], p["motivo"]])
            wp.cell(wp.max_row, len(ident) + 2).fill = _AMARELO
            wp.cell(wp.max_row, 2 + ident.index("Dia")).number_format = "dd/mm/yyyy"
        wp.auto_filter.ref = wp.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
