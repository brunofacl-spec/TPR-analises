"""
verificacao.py - Verificação do planeamento: duplicações, horários e dados.

Trabalha sobre a lista de carreiras devolvida por parse_network_xlsm.
Notas sobre os dados que condicionam as regras:
  * As horas são locais. Entre Portugal e Espanha há 1 h de diferença, que tem
    de ser descontada antes de calcular velocidades.
  * 'Km Acum.' é, apesar do nome, a distância de cada troço.
  * Uma carreira pode ter vários trajetos (N.ºPar volta a 1); entre eles a
    viatura fica parada no mesmo local, às vezes mais de 10 horas.
"""
from __future__ import annotations

import collections
import io
import re
from typing import Iterator, Optional

import openpyxl
import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from src.parser import _fmt_minutes, _time_to_minutes
from src.periodicidade import parse_periodicidade

DIA = 1440
COLUNAS = ["Gravidade", "Grupo", "Verificação", "Carreira", "Designação",
           "Rede", "Região", "Periodicidade", "Paragem", "Detalhe"]

# Um intervalo de horas acima disto é lido como hora a andar para trás, e não
# como passagem da meia-noite. A maior pausa legítima da rede é 13h50.
_MAX_INTERVALO = 14 * 60

_ESPANHA = ("villaverde", "coslada", "san fernando", "sevilha", "espanha", "merida",
            "oviedo", "ovd1", "barcelona", "svq", "cacesa", "caceres", "asturias",
            "co benavente")  # Benavente de Zamora; 'PC Diga (Benavente)' é em Portugal
# Locais onde é normal passar várias vezes no mesmo trajeto
_CENTRO = re.compile(r"^(CO|CPL|CLD|COI|CL|EPA)\b", re.I)
_HORA = re.compile(r"(?<![\d/:])([01]?\d|2[0-3])[:hH]([0-5]\d)(?!\d)")


def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def _local(paragem) -> str:
    """Identifica o local pelo código postal, quando o nome começa por um."""
    m = re.match(r"\s*(\d{4})\b", str(paragem or ""))
    return m.group(1) if m else _norm(paragem)


def _espanha(paragem: str) -> bool:
    return any(k in _norm(paragem) for k in _ESPANHA)


def _min(v: Optional[int]) -> Optional[int]:
    return None if v is None else int(v) % DIA


def _intervalo(de: int, ate: int) -> int:
    """Minutos de 'de' até 'ate' no relógio; negativo se a hora anda para trás."""
    d = (ate - de) % DIA
    return d - DIA if d > _MAX_INTERVALO else d


def _dias(route: dict) -> frozenset[int]:
    return parse_periodicidade(route.get("periodicidade") or "")


def _trajetos(stops: list[dict]) -> Iterator[list[dict]]:
    """Divide as paragens em trajetos (N.ºPar volta a 1)."""
    atual: list[dict] = []
    for s in stops:
        if atual and s.get("n_par") == 1:
            yield atual
            atual = []
        atual.append(s)
    if atual:
        yield atual


def _linha(route, gravidade, grupo, verificacao, paragem, detalhe) -> dict:
    return dict(zip(COLUNAS, [
        gravidade, grupo, verificacao, route["carreira"], route.get("designacao") or "",
        route.get("sub_rede") or route.get("rede") or "", route.get("regiao") or "",
        route.get("periodicidade") or "", paragem, detalhe,
    ]))


# ---------------------------------------------------------------------------
# 1. Duplicações
# ---------------------------------------------------------------------------

def _duplicacoes(routes: list[dict]) -> list[dict]:
    G = "Duplicações"
    out = []

    por_codigo = collections.defaultdict(list)
    por_horario = collections.defaultdict(list)
    for r in routes:
        por_codigo[r["carreira"]].append(r)
        chave = tuple((_norm(s["paragem"]), _min(s["hpc"]), _min(s["hpp"])) for s in r["stops"])
        por_horario[chave].append(r)

    for grupo in por_codigo.values():
        for i, r in enumerate(grupo):
            for outro in grupo[:i]:
                if _dias(r) == _dias(outro):
                    out.append(_linha(r, "Erro", G, "Carreira repetida", "",
                                      "Mesmo código e mesma periodicidade"))
                elif _dias(r) & _dias(outro):
                    out.append(_linha(r, "Erro", G, "Carreira repetida", "",
                                      f"Mesmo código e periodicidade sobreposta com '{outro['periodicidade']}'"))

    for grupo in por_horario.values():
        for i, r in enumerate(grupo):
            for outro in grupo[:i]:
                if r["carreira"] != outro["carreira"] and _dias(r) & _dias(outro):
                    out.append(_linha(
                        r, "Aviso", G, "Mesmas paragens e horários", "",
                        f"Igual à {outro['carreira']} ({outro['designacao']}, "
                        f"{outro['periodicidade']}, {outro['transportador']})"))

    for r in routes:
        for trajeto in _trajetos(r["stops"]):
            vistos: dict[str, dict] = {}
            for i, s in enumerate(trajeto):
                nome = _local(s["paragem"])
                seguida = i > 0 and _local(trajeto[i - 1]["paragem"]) == nome
                ida_volta = (i == len(trajeto) - 1 and not seguida
                             and nome == _local(trajeto[0]["paragem"]))
                if nome in vistos and not ida_volta and (seguida or not _CENTRO.match(s["paragem"])):
                    ant = vistos[nome]
                    out.append(_linha(
                        r, "Aviso" if seguida else "Verificar", G, "Paragem repetida", s["paragem"],
                        f"No mesmo trajeto às {_fmt_minutes(ant['hpc'])} e às {_fmt_minutes(s['hpc'])}"
                        + (" (seguidas)" if seguida else "")))
                vistos[nome] = s
    return out


# ---------------------------------------------------------------------------
# 2. Horários
# ---------------------------------------------------------------------------

def _horarios(routes: list[dict], vel_max: float, vel_min: float) -> list[dict]:
    G = "Horários"
    out = []
    for r in routes:
        ant = None
        for i, s in enumerate(r["stops"]):
            nome, hc, hp = s["paragem"], _min(s["hpc"]), _min(s["hpp"])
            if hc is None or hp is None:
                out.append(_linha(r, "Erro", G, "Hora em falta", nome,
                                  f"Chegada {_fmt_minutes(hc) or '—'}, partida {_fmt_minutes(hp) or '—'}"))
                ant = None
                continue

            parado = _intervalo(hc, hp)
            if parado < 0:
                out.append(_linha(r, "Erro", G, "Partida antes da chegada", nome,
                                  f"Chega {_fmt_minutes(hc)}, parte {_fmt_minutes(hp)}"))
            elif s.get("tp") is not None and s["tp"] != parado:
                out.append(_linha(r, "Aviso", G, "Tempo não bate com as horas", nome,
                                  f"T.Paragem {s['tp']:g} min, mas as horas dão {parado} min"))

            if ant is not None:
                n0, n1 = ant.get("n_par"), s.get("n_par")
                if n0 and n1 and n1 != 1 and n1 != n0 + 1:
                    out.append(_linha(r, "Erro", G, "Paragens fora de ordem", nome,
                                      f"N.ºPar passa de {n0} para {n1}"))
                hp0 = _min(ant["hpp"])
                transito = _intervalo(hp0, hc)
                mesmo_local = _norm(ant["paragem"]) == _norm(nome)
                if transito < 0:
                    out.append(_linha(r, "Erro", G, "Paragens fora de ordem", nome,
                                      f"Chega {_fmt_minutes(hc)}, antes da partida anterior "
                                      f"({_fmt_minutes(hp0)}, {ant['paragem']})"))
                else:
                    tt = s.get("tt")
                    if tt is not None and tt != transito and not (tt == 0 and (mesmo_local or n1 == 1)):
                        out.append(_linha(r, "Aviso", G, "Tempo não bate com as horas", nome,
                                          f"T.Trânsito {tt:g} min, mas as horas dão {transito} min"))
                    if not mesmo_local:
                        out.extend(_velocidade(r, ant, s, transito, vel_max, vel_min))
            ant = s

        out.extend(_hora_designacao(r))
    return out


def _velocidade(r, ant, s, transito, vel_max, vel_min) -> list[dict]:
    G, V = "Horários", "Velocidade sem sentido"
    km = s.get("km")
    troco = f"{ant['paragem']} → {s['paragem']}"
    real = transito + 60 * (_espanha(ant["paragem"]) - _espanha(s["paragem"]))
    if real <= 0:
        return [_linha(r, "Erro", G, V, s["paragem"], f"{troco}: {real} min de trânsito")]
    if not km:
        return []
    vel = km * 60 / real
    txt = f"{troco}: {km:g} km em {real} min = {vel:.0f} km/h"
    # Horas arredondadas a 5 min: nos troços curtos só conta o que passa com folga
    if km * 60 / (real + 5) > vel_max:
        return [_linha(r, "Erro" if vel > 1.3 * vel_max else "Aviso", G, V, s["paragem"], txt)]
    if vel < vel_min and real >= 30:
        return [_linha(r, "Verificar", G, V, s["paragem"], txt)]
    return []


def _hora_designacao(r: dict) -> list[dict]:
    horas = [int(h) * 60 + int(m) for h, m in _HORA.findall(r.get("designacao") or "")]
    partidas = [_min(s["hpp"]) for s in r["stops"]]
    out = []
    for i, h in enumerate(horas):
        # A 1.ª hora é a partida da origem; as seguintes são partidas mais à frente
        if h == partidas[0] or (i > 0 and h in partidas):
            continue
        real = f"partida real {_fmt_minutes(partidas[0])}" if i == 0 else "não há partida a essa hora"
        extra = next((f"; é a hora de {'partida' if h == _min(s['hpp']) else 'chegada'} em {s['paragem']}"
                      for s in r["stops"] if h in (_min(s["hpc"]), _min(s["hpp"]))), "")
        out.append(_linha(r, "Aviso", "Horários", "Hora da designação ≠ partida",
                          r["stops"][0]["paragem"], f"Designação diz {_fmt_minutes(h)}, {real}{extra}"))
    return out


# ---------------------------------------------------------------------------
# 3. Dados em falta ou incoerentes
# ---------------------------------------------------------------------------

def _dados(routes: list[dict]) -> list[dict]:
    G = "Dados"
    out = []
    for r in routes:
        for campo, nome in (("transportador", "Transportador"), ("veiculo", "Viatura"),
                            ("sub_rede", "Sub-rede"), ("regiao", "Região"),
                            ("periodicidade", "Periodicidade")):
            if not r.get(campo):
                out.append(_linha(r, "Erro", G, f"{nome} em falta", "", ""))
        for a, b in zip(r["stops"], r["stops"][1:]):
            if not b.get("km") and _norm(a["paragem"]) != _norm(b["paragem"]):
                novo = b.get("n_par") == 1
                out.append(_linha(r, "Verificar" if novo else "Aviso", G, "Km nulos", b["paragem"],
                                  f"{a['paragem']} → {b['paragem']} sem km"
                                  + (" (deslocação entre trajetos)" if novo else "")))

    # Região que destoa das restantes carreiras com a mesma origem
    por_origem = collections.defaultdict(collections.Counter)
    for r in routes:
        if r.get("regiao"):
            por_origem[_norm(r["stops"][0]["paragem"])][r["regiao"]] += 1
    for r in routes:
        cont = por_origem[_norm(r["stops"][0]["paragem"])]
        if not r.get("regiao") or not cont:
            continue
        regiao, n = cont.most_common(1)[0]
        total = sum(cont.values())
        if regiao != r["regiao"] and total >= 5 and n / total >= 0.8:
            out.append(_linha(r, "Verificar", G, "Região não bate com a origem",
                              r["stops"][0]["paragem"],
                              f"Está em {r['regiao']}; {n} de {total} carreiras desta origem são {regiao}"))
    return out


def _fora_horario(routes: list[dict], centros: dict[str, tuple[int, int]]) -> list[dict]:
    out = []
    for r in routes:
        for i, s in enumerate(r["stops"]):
            hc, horario = _min(s["hpc"]), centros.get(_norm(s["paragem"]))
            if i == 0 or hc is None or horario is None:
                continue
            abre, fecha = horario
            if abre == fecha:  # 24 horas
                continue
            aberto = abre <= hc <= fecha if abre < fecha else (hc >= abre or hc <= fecha)
            if not aberto:
                out.append(_linha(r, "Aviso", "Dados", "Chegada fora do horário do centro", s["paragem"],
                                  f"Chega {_fmt_minutes(hc)}; aberto {_fmt_minutes(abre)}–{_fmt_minutes(fecha)}"))
    return out


def _absolutos(stops: list[dict]) -> list[tuple[Optional[int], Optional[int]]]:
    """Horas em minutos desde as 00:00 do dia de início (partida da origem)."""
    out, rel = [], None
    for s in stops:
        par = []
        for h in (_min(s["hpc"]), _min(s["hpp"])):
            if h is None:
                par.append(None)
                continue
            rel = h if rel is None else rel + _intervalo(rel % DIA, h)
            par.append(rel)
        out.append(tuple(par))
    # O dia de início é o da partida, mesmo que a chegada à origem seja na véspera
    desvio = (out[0][1] or 0) // DIA * DIA if out else 0
    return [tuple(None if v is None else v - desvio for v in p) for p in out]


def _enlaces(routes: list[dict], margem: int, espera_max: int) -> list[dict]:
    """Concentrações R2 cuja chegada ao centro não apanha a R1 com margem."""
    semana = 7 * DIA
    partidas = collections.defaultdict(list)  # centro → [(minuto da semana, carreira)]
    for r in routes:
        if not str(r.get("rede")).startswith("R1"):
            continue
        for s, (_, hp) in list(zip(r["stops"], _absolutos(r["stops"])))[:-1]:
            if hp is not None:
                for d in _dias(r):
                    partidas[_norm(s["paragem"])].append(((d * DIA + hp) % semana, r["carreira"]))

    out = []
    for r in routes:
        if not str(r.get("rede")).startswith("R2") or "conc" not in _norm(r.get("designacao")):
            continue
        fim = r["stops"][-1]
        hc = _absolutos(r["stops"])[-1][0]
        saidas = partidas.get(_norm(fim["paragem"]))
        if hc is None or not saidas:
            continue
        casos = collections.defaultdict(list)
        for d in sorted(_dias(r)):
            chega = d * DIA + hc
            esperas = sorted(((t - chega) % semana, c) for t, c in saidas)
            perdida = next((e for e in esperas if e[0] < margem), None)
            boa = next((e for e in esperas if e[0] >= margem), None)
            if boa and boa[0] <= espera_max:
                continue
            txt = f"Chega {_fmt_minutes(hc)}; "
            txt += (f"a R1 {perdida[1]} parte {perdida[0]} min depois; " if perdida else "")
            txt += (f"a seguinte com ≥{margem} min é a {boa[1]}, {boa[0] // 60}h{boa[0] % 60:02d} depois"
                    if boa else f"não há R1 com ≥{margem} min")
            casos[(bool(perdida), txt)].append("Seg Ter Qua Qui Sex Sáb Dom".split()[d])
        for (perdida, txt), dias in casos.items():
            out.append(_linha(r, "Aviso" if perdida else "Verificar", "Dados",
                              "Concentração R2 sem margem para a R1", fim["paragem"],
                              f"{txt} [{', '.join(dias)}]"))
    return out


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def ler_horario_centros(file) -> dict[str, tuple[int, int]]:
    """Lê um .xlsx com as colunas Paragem, Abertura e Fecho."""
    df = pd.read_excel(file, engine="openpyxl")
    df.columns = [_norm(c) for c in df.columns]
    if not {"paragem", "abertura", "fecho"} <= set(df.columns):
        raise ValueError("O horário dos centros precisa das colunas Paragem, Abertura e Fecho.")
    out = {}
    for _, row in df.iterrows():
        a, f = _time_to_minutes(row["abertura"]), _time_to_minutes(row["fecho"])
        if pd.notna(row["paragem"]) and a is not None and f is not None:
            out[_norm(row["paragem"])] = (a, f)
    if not out:
        raise ValueError("O horário dos centros não tem nenhuma linha com horas válidas (hh:mm).")
    return out


def verificar_planeamento(
    routes: list[dict],
    horario_centros: Optional[dict[str, tuple[int, int]]] = None,
    margem_enlace: int = 30,
    espera_max: int = 180,
    vel_max: float = 110,
    vel_min: float = 10,
) -> tuple[pd.DataFrame, list[str]]:
    """Devolve (anomalias, lista do que não foi possível verificar)."""
    routes = [r for r in routes if r.get("stops")]
    linhas = _duplicacoes(routes) + _horarios(routes, vel_max, vel_min) + _dados(routes)
    linhas += _enlaces(routes, margem_enlace, espera_max)

    nao_verificado = ["TPR contra região: o ficheiro de rede não é lido com uma coluna TPR; "
                      "em vez disso compara-se a região com a origem."]
    if horario_centros:
        linhas += _fora_horario(routes, horario_centros)
    else:
        nao_verificado.append("chegadas fora do horário dos centros: falta a tabela de horários.")

    df = pd.DataFrame(linhas, columns=COLUNAS)
    ordem = {"Erro": 0, "Aviso": 1, "Verificar": 2}
    df = df.sort_values(["Gravidade", "Grupo", "Verificação", "Carreira"], kind="stable",
                        key=lambda c: c.map(ordem) if c.name == "Gravidade" else c.astype(str))
    return df.reset_index(drop=True), nao_verificado


def anomalias_para_xlsx(df: pd.DataFrame, nao_verificado: list[str]) -> bytes:
    wb = openpyxl.Workbook()
    resumo = wb.active
    resumo.title = "Resumo"
    resumo.append(["Grupo", "Verificação", "Gravidade", "N.º"])
    for chave, n in df.groupby(["Grupo", "Verificação", "Gravidade"]).size().items():
        resumo.append([*chave, int(n)])
    resumo.append([])
    for msg in nao_verificado:
        resumo.append(["Não verificado", msg])

    ws = wb.create_sheet("Anomalias")
    ws.append(COLUNAS)
    cores = {"Erro": "F8CBAD", "Aviso": "FFE699", "Verificar": "DDEBF7"}
    for row in df.itertuples(index=False):
        ws.append(list(row))
        ws.cell(ws.max_row, 1).fill = PatternFill("solid", fgColor=cores[row[0]])
    ws.auto_filter.ref = ws.dimensions

    larguras = {"Resumo": [16, 40, 12, 8], "Anomalias": [11, 13, 36, 12, 48, 14, 18, 18, 36, 100]}
    for folha in (resumo, ws):
        folha.freeze_panes = "A2"
        for i, w in enumerate(larguras[folha.title], start=1):
            folha.cell(1, i).font = Font(bold=True)
            folha.column_dimensions[get_column_letter(i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
