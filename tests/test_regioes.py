import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.regioes import e_sul


@pytest.mark.parametrize("regiao, sul", [
    ("OCS/Lisboa", True), ("OCS/Évora", True), ("OLX/OLX", True), ("CO PAL/PAL", True),
    ("CO RIO/RIO", True), ("CO PIN/PIN", True), ("SEX/CRIO", True), ("SBC/CMRL", True),
    ("EIB/CBVT", True), ("EIB/CMER", False),
    ("OCC/Coimbra", False), ("OCN/Porto", False), ("CO MAD/Coslada", False), ("", False), (None, False),
])
def test_e_sul(regiao, sul):
    assert e_sul(regiao) is sul


@pytest.mark.parametrize("local, centro", [
    ("CO S MARL LISBOA", "CO S MARL"), ("CPL-S ", "CPL-S"), ("7750 MÉRTOLA", "Postos do Sul"),
    ("CAD 7500 VNS ANDRÉ", "Postos do Sul"), ("OCP ALVERCA", "Postos do Sul"), ("2490 OURÉM", ""),
    ("2300 TOMAR + 2240 F. ZÊZERE", ""), ("9900 HORTA", ""), ("CO N PERAFITA", ""), (None, ""),
])
def test_centro_que_valida(local, centro):
    from src.regioes import centro_que_valida
    assert centro_que_valida(local) == centro
