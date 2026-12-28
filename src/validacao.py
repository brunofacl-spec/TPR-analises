"""
validacao.py - Que viagens da execução podem ser validadas sem intervenção.

Uma viagem só é validável se não faltar nada nem houver nada de estranho:
  * todas as linhas têm hora real ou estão canceladas;
  * cada atraso de 10 min ou mais tem anomalia;
  * cada anomalia, cancelamentos incluídos, tem causa e responsabilidade;
  * as linhas realizadas têm ocupação (ver _sem_ocupacao);
  * as horas são coerentes (ver _alertas).
"""
from __future__ import annotations

import datetime
import io
from typing import Optional

import openpyxl
import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from src.drivian import (
    CANCELADA, LIMIAR_ANOMALIA, _data, _hora, _vazio, _viagens, calcular_atraso,
)
from src.regioes import centro_que_valida

VALIDAR, REVER, COMPLETAR = "Validar", "Rever", "Completar"
ADIANTAMENTO_MAX = 180  # min; acima disto a hora real pode ser de outra viagem
COLUNAS = ["Decisão", "Motivo", "Centro que valida", "Carreira", "Trajeto", "Ligação", "TP/RE", "Transportador",
           "Início", "Linhas", "Com hora real", "Canceladas", "Atraso máx. (min)", "Fonte", "Validada", "Local de fim"]


def _instante(l: dict, campo: str) -> Optional[datetime.datetime]:
    """Data e hora do campo; o Real fica no dia mais perto do Previsto."""
    d, p, h = _data(l.get("dia")), _hora(l.get("previsto")), _hora(l.get(campo))
    if d is None or p is None or h is None:
        return None
    prev = datetime.datetime.combine(d, p)
    seg = (datetime.datetime.combine(d, h) - prev).total_seconds()
    return prev + datetime.timedelta(seconds=(seg + 43200) % 86400 - 43200)


def _alertas(linhas: list[dict]) -> list[str]:
    out = []
    ant = None
    recua = adiantada = atraso_errado = False
    for l in linhas:
        real, prev = _instante(l, "real"), _instante(l, "previsto")
        if real is None:
            continue
        recua |= ant is not None and real < ant
        ant = real
        adiantada |= (prev - real).total_seconds() > ADIANTAMENTO_MAX * 60
        registado = l.get("atraso_min")
        if not _vazio(registado):
            atraso_errado |= abs(registado - calcular_atraso(l["previsto"], l["real"])) > 1
    if recua:
        out.append("Horas reais fora de ordem")
    if adiantada:
        out.append(f"Mais de {ADIANTAMENTO_MAX // 60} h de adiantamento")
    if atraso_errado:
        out.append("Atraso não bate com as horas")
    previstos = [p for p in (_instante(l, "previsto") for l in linhas) if p]
    if previstos and previstos[-1] - previstos[0] > datetime.timedelta(hours=48):
        out.append("Data errada")
    return out


def _sem_ocupacao(l: dict) -> bool:
    """O Drivian recusa validar linhas sem ocupação do veículo nem do reboque.

    Com reboque basta a do reboque. As linhas canceladas não precisam.
    """
    if str(l.get("anomalia") or "").strip() == CANCELADA:
        return False
    if not _vazio(l.get("Atrelado")):
        return _vazio(l.get("Ocupação Atrelado"))
    return _vazio(l.get("ocupacao")) and _vazio(l.get("Ocupação Atrelado"))


def classificar(linhas: list[dict]) -> tuple[str, str]:
    """(decisão, motivo) para as linhas de uma viagem."""
    cancelada = [str(l.get("anomalia") or "").strip() == CANCELADA for l in linhas]
    com_real = [not _vazio(l.get("real")) for l in linhas]
    faltam = sum(not c and not r for c, r in zip(cancelada, com_real))
    if faltam:
        return COMPLETAR, "Sem nenhuma hora real" if not any(com_real) else "Faltam horas reais"
    if any(not _vazio(l.get("anomalia")) and (_vazio(l.get("causa")) or _vazio(l.get("responsabilidade")))
           for l in linhas):
        return COMPLETAR, "Anomalia sem causa ou responsabilidade"
    if any(_vazio(l.get("anomalia")) and r and (calcular_atraso(l.get("previsto"), l["real"]) or 0) >= LIMIAR_ANOMALIA
           for l, r in zip(linhas, com_real)):
        return COMPLETAR, f"Atraso de {LIMIAR_ANOMALIA} min ou mais sem anomalia"
    if any(_sem_ocupacao(l) for l in linhas):
        return COMPLETAR, "Falta a ocupação"
    alertas = _alertas(linhas)
    if alertas:
        return REVER, "; ".join(alertas)
    if all(cancelada):
        return VALIDAR, "Cancelada, com causa"
    if any(cancelada):
        return VALIDAR, "Parte cancelada com causa, resto completo"
    if any(not _vazio(l.get("anomalia")) for l in linhas):
        return VALIDAR, "Completa, atrasos justificados"
    return VALIDAR, "Completa, sem anomalias"


def analisar(exec_df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por viagem (carreira + trajeto + início), com a decisão."""
    if "Validada" not in exec_df.columns:
        raise ValueError("A execução não tem a coluna 'Validada'.")
    linhas = exec_df.astype(object).where(exec_df.notna(), None).to_dict("records")
    viagens = _viagens(linhas, "carreira", "trajeto", "ordem", "dia", "previsto")
    vezes: dict[tuple, int] = {}
    for v in viagens:
        k = (v["carreira"], v["data"], v["hora"])
        vezes[k] = vezes.get(k, 0) + 1
    out = []
    for v in viagens:
        ls = v["linhas"]
        p = ls[0]
        decisao, motivo = classificar(ls)
        if vezes[(v["carreira"], v["data"], v["hora"])] > 1:
            decisao, motivo = REVER, "Viagem lançada mais de uma vez"
        atrasos = [l["atraso_min"] for l in ls if not _vazio(l.get("atraso_min"))]
        inicio = datetime.datetime.combine(v["data"], v["hora"]) if v["data"] and v["hora"] else None
        out.append([
            decisao, motivo, centro_que_valida(ls[-1].get("designacao_paragem")), v["carreira"], v["trajeto"],
            p.get("ligacao"), p.get("tp_re"), p.get("Transportador"), inicio, len(ls),
            sum(not _vazio(l.get("real")) for l in ls),
            sum(str(l.get("anomalia") or "").strip() == CANCELADA for l in ls),
            max(atrasos) if atrasos else None, p.get("Fonte"), p.get("Validada"),
            ls[-1].get("designacao_paragem"),
        ])
    return pd.DataFrame(out, columns=COLUNAS)


def por_validar(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["Validada"] != "Sim"].sort_values(["Início", "Carreira"], kind="stable")


def para_xlsx(df: pd.DataFrame) -> bytes:
    """Resumo e uma folha por decisão, só com as viagens por validar."""
    df = por_validar(df)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Resumo"
    ws.append(["Decisão", "Motivo", "Acabam nos centros do Sul", "Restantes", "Total"])
    for (d, m), g in df.groupby(["Decisão", "Motivo"]):
        sul = int((g["Centro que valida"] != "").sum())
        ws.append([d, m, sul, len(g) - sul, len(g)])
    ws.append(["Total", "", *(f"=SUM({c}2:{c}{ws.max_row})" for c in "CDE")])
    cores = {VALIDAR: "C6EFCE", REVER: "FFE699", COMPLETAR: "F8CBAD"}
    for decisao, cor in cores.items():
        wf = wb.create_sheet(decisao)
        wf.append(COLUNAS[1:])
        for row in df[df["Decisão"] == decisao].itertuples(index=False):
            wf.append([None if _vazio(x) else x for x in row[1:]])
        for c in wf["H"][1:]:
            c.number_format = "dd/mm/yyyy hh:mm"
        wf.auto_filter.ref = wf.dimensions
        wf.sheet_properties.tabColor = cor
    larguras = [40, 18, 14, 9, 55, 12, 16, 17, 8, 14, 11, 17, 14, 10, 34]
    for f in wb:
        f.freeze_panes = "A2"
        for i, w in enumerate([14, 44, 27, 12, 10] if f is ws else larguras, start=1):
            f.column_dimensions[get_column_letter(i)].width = w
        for c in f[1]:
            c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="DDEBF7")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
