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
