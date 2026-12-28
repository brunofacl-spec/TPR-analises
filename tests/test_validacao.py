import io
import os
import sys

import openpyxl
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src import validacao as V


def viagem(**por_linha):
    """Viagem nocturna de 4 linhas; por_linha: campo=[4 valores]."""
    base = dict(carreira=["1"] * 4, trajeto=["1"] * 4, ordem=[1, 2, 3, 4], cp=list("CPCP"),
                dia=["2026-12-17"] + ["2026-12-18"] * 3,
                previsto=["23:45:00", "00:15:00", "02:00:00", "02:10:00"],
                real=["23:50:00", "00:14:10", "02:05:00", "02:10:30"],
                atraso_min=[5.0, 0.0, 5.0, 0.0], anomalia=[None] * 4, causa=[None] * 4,
                responsabilidade=[None] * 4, tp_re=["SEX/CMRL"] * 4, ocupacao=[0, 80, 80, 0], ligacao=["X"] * 4,
                designacao_paragem=["CPL-N", "CPL-N", "CPL-S", "CPL-S"], Validada=["Não"] * 4)
    base.update(por_linha)
    return pd.DataFrame(base)


def decisao(**kw):
    r = V.analisar(viagem(**kw))
    assert len(r) == 1
    return r.iloc[0]["Decisão"]


C4 = ["CANCELADA"] * 4


@pytest.mark.parametrize("campos, esperado", [
    ({}, V.VALIDAR),
    (dict(real=["23:50:00", None, "02:05:00", "02:10:30"]), V.COMPLETAR),
    (dict(real=["23:50:00", "00:30:00", "02:05:00", "02:10:30"], atraso_min=[5.0, 15.0, 5.0, 0.0]), V.COMPLETAR),
    (dict(real=["23:50:00", "00:30:00", "02:05:00", "02:10:30"], atraso_min=[5.0, 15.0, 5.0, 0.0],
          anomalia=[None, "ATRASO PARTIDA", None, None], causa=[None, "AVARIA", None, None],
          responsabilidade=[None, "CARGA", None, None]), V.VALIDAR),
    (dict(real=[None] * 4, atraso_min=[None] * 4, anomalia=C4), V.COMPLETAR),
    (dict(real=[None] * 4, atraso_min=[None] * 4, ocupacao=[None] * 4, anomalia=C4, causa=["SUSPENSA"] * 4,
          responsabilidade=["OIR"] * 4), V.VALIDAR),
    (dict(real=["23:50:00", "00:14:10", "00:05:00", "02:10:30"], atraso_min=[5.0, 0.0, 0.0, 0.0]), V.REVER),
    (dict(ocupacao=[0, None, 80, 0]), V.COMPLETAR),
    ({"ocupacao": [0, None, None, 0], "Atrelado": ["C1"] * 4, "Ocupação Atrelado": [0, 30, 30, 0]}, V.VALIDAR),
    ({"ocupacao": [0, 50, 50, 0], "Atrelado": ["C1"] * 4, "Ocupação Atrelado": [0, None, 30, 0]}, V.COMPLETAR),
    (dict(real=["20:00:00", "00:14:10", "02:05:00", "02:10:30"], atraso_min=[0.0, 0.0, 5.0, 0.0]), V.REVER),
])
def test_decisao(campos, esperado):
    assert decisao(**campos) == esperado


def test_lancada_duas_vezes_e_xlsx():
    df = V.analisar(pd.concat([viagem(), viagem(trajeto=[None] * 4)], ignore_index=True))
    assert list(df["Decisão"]) == [V.REVER] * 2
    ja = V.analisar(viagem(Validada=["Sim"] * 4))
    wb = openpyxl.load_workbook(io.BytesIO(V.para_xlsx(pd.concat([df, ja]))))
    assert wb.sheetnames == ["Resumo", "Validar", "Rever", "Completar"]
    assert wb["Rever"].max_row == 3 and wb["Validar"].max_row == 1


def test_sem_coluna_validada():
    with pytest.raises(ValueError):
        V.analisar(viagem().drop(columns="Validada"))


def test_valida_o_responsavel_pelo_local_de_fim():
    r = V.analisar(viagem(tp_re=["NCR/CPLN"] * 4)).iloc[0]
    assert (r["Centro que valida"], r["Local de fim"]) == ("CPL-S", "CPL-S")
    r = V.analisar(viagem(designacao_paragem=["CPL-S", "CPL-S", "CPL-N", "CPL-N"])).iloc[0]
    assert r["Centro que valida"] == ""
