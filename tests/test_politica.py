"""Pruebas de la republica: constitucion, votos, leyes y flujo."""
import os
import shutil
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "tgbot"))

import politica  # noqa: E402


class TestPolitica(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="politica-")
        politica.BASE = self.tmp
        politica.CONSTITUCION = os.path.join(self.tmp, "constitucion.json")
        politica.PROYECTOS = os.path.join(self.tmp, "proyectos.jsonl")
        politica.HISTORIA = os.path.join(self.tmp, "historia.jsonl")
        politica.MD = os.path.join(self.tmp, "constitucion.md")
        politica.MD_RAIZ = os.path.join(self.tmp, "CONSTITUCION.md")
        politica.reiniciar()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_constitucion_y_flujo_inicial(self):
        datos = politica.constitucion()
        self.assertEqual(datos["sistema"], "republica_parlamentaria")
        self.assertGreaterEqual(len(datos["articulos"]), 7)
        flujo = politica.flujo()
        self.assertTrue(flujo["verificar"])
        self.assertTrue(flujo["dos_equipos"])
        self.assertEqual(flujo["web"], "expertos")
        self.assertEqual(politica.estado()["bancas_totales"], 100)

    def test_judicial_bloquea_cambio_fundamental(self):
        proyecto = politica._proponer_sin_llm(
            "ley sin verificacion", "prohibir verificar y confiar en el modelo")
        proyecto["efecto"] = {"verificar": False}
        ok, motivo = politica.revisar(proyecto)
        self.assertFalse(ok)
        self.assertIn("art-1", motivo)

    def test_ley_sancionada_cambia_el_flujo(self):
        proyecto = politica._proponer_sin_llm(
            "ley de verificacion obligatoria y fuentes expertas",
            "verificar siempre con sympy y usar fuentes expertas")
        proyecto["efecto"] = {"rondas": 5}
        votos = politica.votar(proyecto, __import__("random").Random(1))
        self.assertIn(votos["resultado"], ("aprobado", "rechazado", "vetado"))
        r = politica.sesionar("ley de verificacion obligatoria y 5 rondas",
                              "verificar siempre con sympy, fuentes expertas y "
                              "5 rondas de debate", semilla=1)
        if r.get("sancionada"):
            self.assertEqual(politica.flujo()["rondas"], 5)
        self.assertIn("flujo", r)

    def test_monarquia_absoluta_decide_el_rey(self):
        datos = politica.constitucion()
        datos["sistema"] = "monarquia_absoluta"
        politica._escribir_json(politica.CONSTITUCION, datos)
        proyecto = politica._proponer_sin_llm(
            "ley de orden", "obligatorio control y verificacion")
        votos = politica.votar(proyecto, __import__("random").Random(2))
        self.assertIn("rey", votos)
        self.assertIn(votos["resultado"], ("aprobado", "rechazado"))

    def test_cambiar_sistema_devuelve_resultado(self):
        r = politica.cambiar_sistema("monarquia_absoluta", semilla=3)
        self.assertIn("ok", r)
        if r["ok"]:
            self.assertEqual(politica.constitucion()["sistema"], "monarquia_absoluta")
        else:
            self.assertIn("motivo", r)

    def test_archivo_md(self):
        politica.MD = os.path.join(self.tmp, "constitucion.md")
        politica.MD_RAIZ = os.path.join(self.tmp, "CONSTITUCION.md")
        politica.reiniciar()
        texto = politica.texto_md()
        self.assertIn("Constitucion de Vera", texto)
        self.assertIn("Articulos fundamentales", texto)
        self.assertIn("Flujo vigente", texto)
        self.assertTrue(os.path.isfile(politica.MD))
        self.assertTrue(os.path.isfile(politica.MD_RAIZ))
        self.assertIn(politica.MD_RAIZ, politica.estado()["archivo"])

    def test_decreto_desde_monarquia(self):
        datos = politica.constitucion()
        datos["sistema"] = "monarquia_absoluta"
        politica._escribir_json(politica.CONSTITUCION, datos)
        r = politica.cambiar_sistema("republica_parlamentaria", decreto=True)
        self.assertTrue(r["ok"])
        self.assertEqual(politica.constitucion()["sistema"],
                         "republica_parlamentaria")

    def test_ronda_avanza_y_guarda(self):
        r = politica.ronda("ley de prueba de ronda", semilla=9, debate=False)
        self.assertIn("ronda", r)
        self.assertEqual(politica.estado()["rondas"], 1)
        self.assertTrue(os.path.isfile(politica.MD))
        self.assertIn("Rondas politicas", open(politica.MD, encoding="utf-8").read())

    def test_rebeldes_y_guerra(self):
        import random
        datos = politica.constitucion()
        rng = random.Random(5)
        for _ in range(20):
            datos = politica.constitucion()
            politica._dinamica_rebelde(datos, rng, 0.95)
            if datos.get("rebeldes"):
                break
        self.assertTrue(datos.get("rebeldes"))
        # forzar guerra y terminarla
        datos["rebeldes"][0]["fuerza"] = 0.9
        datos["guerra"] = {"inicio": "x", "gobierno": 0.5, "rebeldes": 0.9,
                           "rondas": 0, "estado": "en curso",
                           "bando_rebelde": [datos["rebeldes"][0]["nombre"]]}
        for _ in range(6):
            desenlace = politica._avanzar_guerra(datos, rng)
            if desenlace:
                break
        self.assertNotEqual(datos["guerra"]["estado"], "en curso")
        self.assertIn(datos["guerra"]["estado"],
                      ("gano el gobierno", "ganaron los rebeldes",
                       "paz negociada"))

    def test_escision_de_grupo(self):
        import random
        datos = politica.constitucion()
        datos["rebeldes"] = [{"id": "reb-1", "nombre": "Frente X",
                              "fuerza": 0.8, "estado": "activo",
                              "cohesion": 0.05, "agravio": "no escuchan"}]
        rng = random.Random(3)
        for _ in range(10):
            politica._dinamica_rebelde(datos, rng, 0.2)
            if len(datos["rebeldes"]) > 1:
                break
        self.assertGreater(len(datos["rebeldes"]), 1)
        self.assertTrue(any(r.get("madre") for r in datos["rebeldes"]))
        self.assertTrue(any(h.get("tipo") == "escision"
                            for h in datos.get("historial", [])))

    def test_reforma_constitucional_cambia_articulo(self):
        proyecto = politica._proponer_sin_llm(
            "reforma de verificacion", "quitar la verificacion obligatoria")
        proyecto["efecto"] = {"verificar": False}
        proyecto["reforma_constitucional"] = True
        proyecto["conflictos"] = [{"articulo": "art-1", "clave": "verificar",
                                   "actual": True, "nuevo": False}]
        politica._sancionar(proyecto)
        datos = politica.constitucion()
        art = next(a for a in datos["articulos"] if a["id"] == "art-1")
        self.assertFalse(art["efecto"]["verificar"])
        self.assertIn("reformado", art)

    def test_ronda_incluye_dinamica(self):
        r = politica.ronda("ley de prueba", semilla=11, debate=False)
        self.assertIn("rebeldes", r)
        self.assertIn("tension", r)
        self.assertIn("guerra", r)

    def test_alianzas(self):
        import random
        rng = random.Random(7)
        datos = politica.constitucion()
        for _ in range(20):
            datos = politica.constitucion()
            politica._alianzas(datos, rng, 0.9)
            if datos.get("alianzas"):
                break
        self.assertTrue(datos.get("alianzas"))
        alianza = datos["alianzas"][0]
        self.assertIn(alianza["tipo"], ("tactica", "estrategica"))
        self.assertEqual(len(alianza["partidos"]), 2)
        self.assertTrue(any(h.get("tipo") == "alianza"
                            for h in datos.get("historial", [])))

    def test_elecciones_populares(self):
        r = politica.elecciones("seguridad", cargo="parlamento", semilla=21,
                                usar_mirofish=False)
        self.assertIn("bancas", r)
        self.assertEqual(sum(r["bancas"].values()), 100)
        r2 = politica.elecciones("presupuesto", cargo="jefe", semilla=22,
                                 usar_mirofish=False)
        self.assertIn("jefe", r2)
        r3 = politica.elecciones("reforma jubilatoria", cargo="tema", semilla=23,
                                 usar_mirofish=False)
        self.assertIn("referendo", r3)
        self.assertIn("a_favor", r3["referendo"])

    def test_no_hay_elecciones_en_monarquia_absoluta(self):
        datos = politica.constitucion()
        datos["sistema"] = "monarquia_absoluta"
        politica._escribir_json(politica.CONSTITUCION, datos)
        r = politica.elecciones(usar_mirofish=False)
        self.assertIn("error", r)

    def test_relato_narrativo(self):
        politica.ronda("ley de relato", semilla=12, debate=False)
        texto = politica.texto_relato()
        self.assertIn("Relato de la Republica de Vera", texto)
        self.assertIn("Las rondas", texto)
        self.assertIn("Epilogo", texto)
        self.assertTrue(os.path.isfile(politica.RELATO_RAIZ))

    def test_render(self):
        r = politica.sesionar("ley de prueba", "verificar siempre", semilla=4)
        texto = politica.render(r)
        self.assertIn("parlamento", texto)
        self.assertIn("resultado", texto)


if __name__ == "__main__":
    unittest.main()
