import datetime as dt
import io
import os
import sys

import openpyxl
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src import drivian

D = dt.date(2026, 12, 18)  # sexta-feira


def h(t):
    return int(t[:2]) * 60 + int(t[3:])


def rota(*stops, **kw):
    r = dict(carreira=1, designacao="X", veiculo="45m3", rede="R1", sub_rede="R1 Exp",
             regiao="OCS/Lisboa", transportador="CTT", periodicidade="2ª a 6ª Feira")
    r.update(kw)
    r["stops"] = [dict(paragem=p, hpc=h(c), hpp=h(q), n_par=n) for p, c, q, n in stops]
    return r


NOCTURNA = rota(("CPL-S", "23:45", "00:15", 1), ("CLD EV", "02:00", "02:10", 2))


def execucao(registos, desvio_min=0, **campos):
    """Execução feita a partir dos próprios registos, com um desvio fixo."""
    linhas = []
    for r in registos:
        q = dt.datetime.combine(r["Dia"], r["Previsto"]) + dt.timedelta(minutes=desvio_min)
        linhas.append(dict(carreira=str(r["Carreira"]), trajeto=str(r["Trajeto"]), ordem=r["Ordem"], cp=r["C/P"],
                           dia=r["Dia"].strftime("%Y-%m-%d"), previsto=str(r["Previsto"]),
                           designacao_paragem=r["Designação Paragem"], real=str(q.time()),
                           real_apl=str(q.time()), real_telemetria=None, anomalia=None, causa=None,
                           responsabilidade=None, viatura=None, ocupacao=None, obs=None))
        linhas[-1].update(campos)
    return linhas


def test_meia_noite():
    r = drivian.gerar_registos(NOCTURNA, D)
    assert [x["Dia"].day for x in r] == [18, 19, 19, 19]
    assert [x["Ordem"] for x in r] == [1, 2, 3, 4]
    assert {x["data de início"].date() for x in r} == {D}
    assert {x["mesmo dia - passa dia"] for x in r} == {"passa dia"}
    assert [x["início - intermédia"] for x in r] == ["início"] + ["intermédia"] * 3


def test_cada_trajeto_recomeca_a_ordem():
    r = drivian.gerar_registos(rota(("A", "05:00", "05:10", 1), ("B", "06:00", "06:10", 2),
                                    ("B", "17:00", "17:10", 1), ("A", "18:00", "18:10", 2)), D)
    assert [(x["Trajeto"], x["Ordem"]) for x in r] == [(t, o) for t in (1, 2) for o in (1, 2, 3, 4)]


@pytest.mark.parametrize("previsto, real, atraso", [
    ("01:00:00", "01:30:34", 30), ("10:00:00", "09:50:00", 0), ("23:55:00", "00:07:10", 12), ("00:05:00", "23:50:00", 0),
])
def test_atraso(previsto, real, atraso):
    assert drivian.calcular_atraso(previsto, real) == atraso


def test_nocturna_em_dias_seguidos_nao_troca_de_viagem():
    ontem = drivian.gerar_registos(NOCTURNA, D - dt.timedelta(days=1))
    hoje = drivian.gerar_registos(NOCTURNA, D)
    exe = drivian.Execucao(pd.DataFrame(execucao(ontem, 40) + execucao(hoje, 5)))
    out, pend = drivian.preencher(hoje, exe)
    assert [r["Atraso"] for r in out] == [5] * 4 and not pend
    # sem a viagem de hoje, não aproveita a de ontem
    out, pend = drivian.preencher(hoje, drivian.Execucao(pd.DataFrame(execucao(ontem, 40))))
    assert all(r["Real"] is None for r in out)
    assert {p["motivo"] for p in pend} == {"Viagem sem execução"}


def test_anomalias_pendentes_e_xlsx():
    r = drivian.gerar_registos(NOCTURNA, D)
    out, pend = drivian.preencher(r, drivian.Execucao(pd.DataFrame(execucao(r, 10))))
    assert [x["Anomalia"] for x in out] == ["ATRASO CHEGADA", "ATRASO PARTIDA"] * 2
    assert len(pend) == 8
    wb = openpyxl.load_workbook(io.BytesIO(drivian.para_xlsx(out, pend)))
    assert wb["Pendentes"].max_row == 9
    assert wb["Sheet1"].cell(2, drivian.COLUNAS.index("Causa") + 1).fill.fgColor.rgb.endswith("FFFF00")


def test_cancelada_nao_pede_hora_real():
    r = drivian.gerar_registos(NOCTURNA, D)
    e = execucao(r, real=None, real_apl=None, anomalia="CANCELADA", causa="SUSPENSA", responsabilidade="OIR")
    out, pend = drivian.preencher(r, drivian.Execucao(pd.DataFrame(e)))
    assert {x["Anomalia"] for x in out} == {"CANCELADA"} and not pend


def test_nao_escreve_por_cima():
    r = drivian.gerar_registos(NOCTURNA, D)
    r[0]["Real"], r[0]["Causa"] = dt.time(23, 46), "MINHA"
    out, _ = drivian.preencher(r, drivian.Execucao(pd.DataFrame(execucao(r, 30, causa="OUTRA"))))
    assert (out[0]["Real"], out[0]["Causa"], out[0]["Atraso"]) == (dt.time(23, 46), "MINHA", 1)
