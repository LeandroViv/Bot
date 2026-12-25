"""Pruebas del modulo personal (conducta) separado de la republica."""
import os
import shutil
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "tgbot"))

import conducta  # noqa: E402


class TestConducta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="conducta-")
        conducta.BASE = self.tmp
        conducta.ELEMENTOS = os.path.join(self.tmp, "elementos.jsonl")
        conducta.REGLAS = os.path.join(self.tmp, "reglas.jsonl")
        conducta.MD = os.path.join(self.tmp, "conducta.md")
        conducta.MD_RAIZ = os.path.join(self.tmp, "CONDUCTA.md")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_agregar_y_derivar_regla(self):
        elemento = conducta.agregar("no trabajar de noche despues de las 20",
                                    "restriccion", 5)
        self.assertIn("id", elemento)
        reglas = conducta.reglas()
        self.assertTrue(reglas)
        self.assertTrue(any("Evitar" in r["texto"] for r in reglas))
        self.assertEqual(conducta.estado()["total"], 1)

    def test_evaluar_choque(self):
        conducta.agregar("no trabajar de noche despues de las 20",
                         "restriccion", 5)
        ev = conducta.evaluar("quiero trabajar de noche en otro proyecto")
        self.assertTrue(ev["choques"])

    def test_prioridades_e_influencia(self):
        conducta.agregar("cuidar la salud y la familia", "meta", 5)
        prioridades = conducta.prioridades()
        self.assertGreater(prioridades["igualdad"], 0.5)
        partidos = [{"nombre": "X", "bancas": 10,
                     "ideologia": {"orden": 0.2, "cambio": 0.5, "tecnica": 0.5,
                                   "libertad": 0.5, "igualdad": 0.2}}]
        conducta.influir(partidos)
        self.assertGreater(partidos[0]["ideologia"]["igualdad"], 0.2)

    def test_md(self):
        conducta.agregar("terminar el modulo de voz", "proyecto", 4)
        texto = conducta.texto_md()
        self.assertIn("Conducta de Leandro", texto)
        self.assertIn("Reglas personales", texto)
        self.assertTrue(os.path.isfile(conducta.MD_RAIZ))


if __name__ == "__main__":
    unittest.main()
