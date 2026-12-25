"""Pruebas de logica cuantica, departamentos goldfish y cuota de requests."""
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "tgbot"))
sys.path.insert(0, os.path.join(RAIZ, "agenda"))

import acervo  # noqa: E402
import cuantica  # noqa: E402
import universidad  # noqa: E402
from mirofish import llm  # noqa: E402


class TestCuantica(unittest.TestCase):
    def test_bell(self):
        r = cuantica.simular(2, [{"gate": "H", "qubits": [0]},
                                 {"gate": "CNOT", "qubits": [0, 1]}])
        self.assertTrue(r["verificado"])
        self.assertAlmostEqual(r["probabilidades"]["00"], 0.5, places=3)
        self.assertAlmostEqual(r["probabilidades"]["11"], 0.5, places=3)
        self.assertAlmostEqual(r["entrelazamiento"], 1.0, places=3)

    def test_x_y_hadamard(self):
        self.assertEqual(cuantica.simular(1, [{"gate": "X", "qubits": [0]}])
                         ["probabilidades"], {"1": 1.0})
        h = cuantica.simular(1, [{"gate": "H", "qubits": [0]}])
        self.assertAlmostEqual(h["probabilidades"]["0"], 0.5, places=3)
        self.assertAlmostEqual(h["probabilidades"]["1"], 0.5, places=3)

    def test_rotacion_normalizada(self):
        r = cuantica.simular(1, [{"gate": "RY", "qubits": [0], "param": 1.1}])
        self.assertAlmostEqual(r["norma"], 1.0, places=6)
        self.assertTrue(r["verificado"])

    def test_render(self):
        salida = cuantica.render(cuantica.simular(2, [{"gate": "H", "qubits": [0]},
                                                     {"gate": "CNOT",
                                                      "qubits": [0, 1]}]))
        self.assertIn("CIRCUITO CUANTICO", salida)
        self.assertIn("|00>", salida)
        self.assertIn("entrelazamiento", salida)

    def test_acervo_tiene_tipo(self):
        self.assertIn("cuantica", acervo.CUPO)


class TestUniversidadGoldfish(unittest.TestCase):
    def test_tema_sin_facultad_va_a_goldfish(self):
        self.assertEqual(universidad.depto_de("como cuido un helecho variegado"),
                         "goldfish")

    def test_profes_goldfish_se_arman(self):
        panel = universidad.profes("goldfish", "como cuido un helecho")
        self.assertTrue(panel)
        self.assertTrue(all(isinstance(p, tuple) and len(p) == 2 for p in panel))


class TestCuota(unittest.TestCase):
    def test_lote_reintenta_los_que_fallan(self):
        original = llm.texto
        fallos = {"n": 0}

        def falso(sistema, user, max_tokens=400, intentos=3):
            if "falla" in user and fallos["n"] == 0:
                fallos["n"] += 1
                return ""
            return "ok"

        llm.texto = falso
        try:
            salida = llm.lote([("s", "falla"), ("s", "anda")], hilos=2)
        finally:
            llm.texto = original
        self.assertEqual(salida, ["ok", "ok"])


if __name__ == "__main__":
    unittest.main()
