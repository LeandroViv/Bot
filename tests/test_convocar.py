"""Pruebas de las personas espontaneas, el acervo compartido y CONVOCAR."""
import os
import random
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "tgbot"))
sys.path.insert(0, os.path.join(RAIZ, "agenda"))

import acervo  # noqa: E402
import acervo_compartido  # noqa: E402
import convocar  # noqa: E402
from mirofish import espontaneas, llm, personas, simulacion  # noqa: E402


class TestEspontaneas(unittest.TestCase):
    def test_nombres_unicos_y_distintos_entre_corridas(self):
        uno = [espontaneas.nombre(random.Random(i)) for i in range(80)]
        otro = [espontaneas.nombre(random.Random(500 + i)) for i in range(80)]
        self.assertEqual(len(set(uno)), len(uno))
        self.assertLess(len(set(uno) & set(otro)), 6)
        for nombre in uno:
            self.assertRegex(nombre, r"^[A-Z][a-z]{3,9}$")

    def test_arquetipos_salen_del_material(self):
        entidades = [{"nombre": "Ministerio de Energia", "tipo": "organizacion"},
                     {"nombre": "Cordoba", "tipo": "lugar"}]
        arqs = espontaneas._arquetipos_del_material(entidades, "tarifa", 6)
        self.assertEqual(len(arqs), 6)
        roles = " ".join(a["rol"] for a in arqs)
        self.assertIn("Ministerio de Energia", roles)
        self.assertIn("Cordoba", roles)
        self.assertTrue(all(-1 <= a["sentimiento"] <= 1 for a in arqs))

    def test_frases_salen_del_material(self):
        material = ("El gobierno aumento la tarifa un 40 por ciento. "
                    "Los consumidores rechazan la medida y piden audiencias.")
        banco = espontaneas._frases_del_material(material, "tarifa")
        for clave in ("pro", "contra", "neutro"):
            self.assertTrue(banco[clave], clave)
        todo = " ".join(banco["pro"] + banco["contra"] + banco["neutro"]).lower()
        self.assertIn("tarifa", todo)


class TestAcervoCompartido(unittest.TestCase):
    CLAVE = "prueba acervo compartido 2026-12-03"

    def tearDown(self):
        piezas = acervo._leer()
        acervo._guardar([p for p in piezas if p.get("clave") != self.CLAVE])

    def test_tipos_nuevos_y_guardado(self):
        self.assertIn("mirofish", acervo.CUPO)
        self.assertIn("panel", acervo.CUPO)
        self.assertIn("arbol", acervo.CUPO)
        piezas = acervo_compartido.guardar("mirofish", self.CLAVE, "test",
                                           cosechar=False)
        self.assertTrue(piezas)
        self.assertEqual(piezas[0]["tipo"], "mirofish")
        self.assertIn("mirofish", acervo.estado()["por_tipo"])

    def test_personas_leen_el_acervo(self):
        acervo_compartido.guardar("definicion", self.CLAVE, "test", cosechar=False)
        cuerpo = personas._cuerpo_prompt("que opinas", [], "")
        self.assertIn("acervo", cuerpo.lower())
        self.assertGreater(len(cuerpo), 200)

    def test_simulacion_lee_el_acervo(self):
        acervo_compartido.guardar("definicion", self.CLAVE, "test", cosechar=False)
        persona = {"nombre": "Prueba", "profesion": "vecino", "sesgo": "critico",
                   "intereses": ["tarifa"], "persona": "opina",
                   "perfiles": {"twitter": {"usuario": "@prueba", "estilo": ""}}}
        _sistema, user = simulacion._prompt(
            persona, "twitter", {"tema": "tarifa"}, None, "", [], [])
        self.assertIn("APRENDIO", user)
        self.assertIn("ACERVO", user.upper())


class TestClasificar(unittest.TestCase):
    def test_tipos(self):
        casos = {
            "resolvé 2x + 3 = 11": "matematica",
            "demostrá que la suma de impares es n al cuadrado": "matematica",
            "es válido el modus ponens": "logica",
            "aconsejame qué hago con el laburo": "consejo",
            "qué opinás de la reforma": "opinion",
            "revisá el código de este archivo y hacelo eficiente": "codigo",
            "contame algo de la historia": "general",
        }
        for pedido, esperado in casos.items():
            self.assertEqual(convocar.clasificar(pedido), esperado, pedido)

    def test_render(self):
        salida = convocar.render({"tipo": "matematica", "verificado": True,
                                  "respuesta": "da 4"})
        self.assertIn("matematica", salida)
        self.assertIn("verificado", salida)


class TestConvocarIntegracion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not llm.disponible():
            raise unittest.SkipTest("sin LLM disponible")

    def test_matematica_pipeline(self):
        r = convocar.convocar(
            "Demostrá que la suma de los primeros n numeros impares es n al cuadrado",
            tipo="matematica", n_equipo=1)
        self.assertNotIn("error", r)
        self.assertTrue(r["respuesta"].strip())
        verificacion = r["partes"]["verificacion"]
        self.assertEqual(verificacion["tipo"], "sympy")
        self.assertIsInstance(verificacion.get("hallazgos"), list)

    def test_verificador_sympy_directo(self):
        import metodo_verificar as mv
        codigo = ("import sympy as sp\n"
                  "n = sp.symbols('n', integer=True, positive=True)\n"
                  "i = sp.symbols('i', integer=True)\n"
                  "suma = sp.summation(2*i - 1, (i, 1, n))\n"
                  "print('VERDADERO' if sp.simplify(suma - n**2) == 0 else 'FALSO')")
        r = mv._verificar_sympy(codigo)
        self.assertTrue(r["ok"], r)


if __name__ == "__main__":
    unittest.main()
