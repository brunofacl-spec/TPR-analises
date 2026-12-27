import io
import os
import sys

import openpyxl
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.parser import parse_network_xlsm
from src.verificacao import anomalias_para_xlsx, ler_horario_centros, verificar_planeamento

REDE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Encadeamento_Rede_Transportes.xlsx")


def h(t):
    return int(t[:2]) * 60 + int(t[3:])


def carreira(cod, *stops, **kw):
    """stops: (paragem, chegada, partida, km[, n_par])"""
    r = dict(carreira=cod, designacao="X", transportador="CTT", veiculo="45m3", rede="R1",
             sub_rede="R1", regiao="OCS/Lisboa", periodicidade="2ª a 6ª Feira")
    r.update(kw)
    r["stops"] = [dict(paragem=s[0], hpc=h(s[1]), hpp=h(s[2]), km=s[3], tp=None, tt=None,
                       n_par=s[4] if len(s) > 4 else i + 1) for i, s in enumerate(stops)]
    return r


def tipos(*routes, **kw):
    df, _ = verificar_planeamento(list(routes), **kw)
    return list(df["Verificação"])


A, B = ("CPL-S", "22:00", "22:15", 0), ("CLD EV", "00:15", "00:30", 140)


def test_nocturna_correcta_nao_da_anomalia():
    assert tipos(carreira(1, A, B)) == []
    # chegada à origem na véspera
    assert tipos(carreira(1, ("CPL-S", "23:45", "00:15", 0), ("CLD EV", "02:15", "02:30", 140))) == []


@pytest.mark.parametrize("outra, n", [("2ª a 6ª Feira", 1), ("6ª Feira", 1), ("Sáb", 0)])
def test_duplicados_dependem_dos_dias(outra, n):
    assert tipos(carreira(1, A, B), carreira(1, A, B, periodicidade=outra)).count("Carreira repetida") == n
    assert tipos(carreira(1, A, B), carreira(2, A, B, periodicidade=outra)).count("Mesmas paragens e horários") == n


def test_paragem_repetida():
    m1, m2 = ("2665 MALVEIRA", "06:30", "06:40", 30), ("2665 MALVEIRA + X", "06:50", "07:00", 5)
    o, f = ("CPL-S", "05:50", "06:00", 0), ("CPL-S", "07:40", "07:50", 30)
    assert tipos(carreira(1, o, m1, m2, f)) == ["Paragem repetida"]
    assert tipos(carreira(1, o, m1, f)) == []
    # segundo trajeto a recomeçar no mesmo local
    assert tipos(carreira(1, o, m1, ("2665 MALVEIRA", "17:00", "17:10", 0, 1),
                          ("CPL-S", "18:00", "18:10", 30, 2))) == []


def test_horas_a_andar_para_tras():
    assert "Partida antes da chegada" in tipos(carreira(1, ("CPL-S", "10:00", "09:30", 0)))
    assert "Paragens fora de ordem" in tipos(
        carreira(1, ("CPL-S", "10:00", "10:10", 0), ("CLD EV", "09:50", "10:20", 140)))
    assert "Paragens fora de ordem" in tipos(carreira(1, A, B + (3,)))


def test_hora_designacao():
    v = "Hora da designação ≠ partida"
    assert v in tipos(carreira(1, A, B, designacao="CPLS / CLD EV 22:00"))
    assert v not in tipos(carreira(1, A, B, designacao="CPLS / CLD EV 22:15 / 00:30"))


def test_velocidade_desconta_fuso_de_espanha():
    es = ("CO VILLAVERDE", "02:30", "02:30", 0)
    assert tipos(carreira(1, es, ("CO S MARL LISBOA", "07:30", "07:45", 631))) == []
    assert tipos(carreira(1, ("CLD EV", "02:30", "02:30", 0), ("CO S MARL LISBOA", "07:30", "07:45", 631))) \
        == ["Velocidade sem sentido"]


def test_dados_em_falta():
    t = tipos(carreira(1, A, B[:3] + (None,), transportador="", veiculo="", sub_rede=""))
    assert set(t) == {"Transportador em falta", "Viatura em falta", "Sub-rede em falta", "Km nulos"}


def test_enlace_r2_r1_com_passagem_de_semana():
    v = "Concentração R2 sem margem para a R1"
    # Chega à CPL-S às 00:10 de sábado
    r2 = carreira(2, ("7000 EVORA", "22:00", "22:10", 0), ("CPL-S", "00:10", "00:20", 140),
                  designacao="Conc.", rede="R2", periodicidade="6ª Feira")
    def r1(p, dias):
        return carreira(1, ("CPL-S", p, p, 0), ("CLD EV", "03:00", "03:10", 140), periodicidade=dias)
    assert v not in tipos(r2, r1("01:00", "Sáb"))
    assert v in tipos(r2, r1("00:20", "Sáb"))
    assert v in tipos(r2, r1("01:00", "6ª Feira"))
    # R1 de 6ª que chega à origem às 23:50 e parte já no sábado
    noite = carreira(1, ("CPL-S", "23:50", "01:00", 0), ("CLD EV", "03:00", "03:10", 140), periodicidade="6ª Feira")
    assert v not in tipos(r2, noite)


def test_horario_centros():
    buf = io.BytesIO()
    pd.DataFrame({"Paragem": ["CLD EV"], "Abertura": ["05:00"], "Fecho": ["23:00"]}).to_excel(buf, index=False)
    buf.seek(0)
    centros = ler_horario_centros(buf)
    assert tipos(carreira(1, A, B), horario_centros=centros) == ["Chegada fora do horário do centro"]
    assert tipos(carreira(1, A, B), horario_centros={"cld ev": (h("20:00"), h("02:00"))}) == []


def test_rede_real_e_relatorio():
    routes = parse_network_xlsm(REDE)["routes"]
    assert len(routes) == 846 and all(r["regiao"] and r["sub_rede"] for r in routes)
    df, nv = verificar_planeamento(routes)
    pares = set(zip(df["Verificação"], df["Carreira"]))
    assert ("Mesmas paragens e horários", 148889131) in pares
    assert ("Tempo não bate com as horas", 144500131) in pares
    wb = openpyxl.load_workbook(io.BytesIO(anomalias_para_xlsx(df, nv)))
    assert wb["Anomalias"].max_row == len(df) + 1
