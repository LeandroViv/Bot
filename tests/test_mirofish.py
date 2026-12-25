"""Pruebas de MiroFish sin Docker.

Correr:  python3 -m unittest discover -s tests -p "test_mirofish*.py" -v
Las de integracion usan el LLM real (NVIDIA) y se saltean si no hay clave.
"""
import json
import os
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "tgbot"))

from mirofish import almacen, llm, personas, simulacion, texto  # noqa: E402
from mirofish.informe import a_html, _fallback  # noqa: E402
from mirofish.render import texto as render_texto  # noqa: E402
from mirofish.grafo import Grafo  # noqa: E402


class TestTexto(unittest.TestCase):
    def test_trocear_respeta_tope_y_conserva_texto(self):
        cuerpo = ("Frase de prueba numero %d con suficiente largo. " * 40) % tuple(range(40))
        trozos = texto.trocear(cuerpo, tope=300, solape=40)
        self.assertGreater(len(trozos), 1)
        self.assertTrue(all(len(t) <= 360 for t in trozos))
        self.assertIn("Frase de prueba numero 0", trozos[0])

    def test_cargar_texto_plano(self):
        dato = texto.cargar("hola mundo")
        self.assertEqual(dato["texto"], "hola mundo")
        self.assertEqual(dato["origen"], "texto")

    def test_cargar_archivo(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write("# Titulo\n\nCuerpo del material.")
            ruta = fh.name
        try:
            dato = texto.cargar(ruta)
            self.assertIn("Cuerpo del material", dato["texto"])
            self.assertTrue(dato["titulo"].endswith(".md"))
        finally:
            os.unlink(ruta)


class TestGrafo(unittest.TestCase):
    def setUp(self):
        self.ruta = tempfile.mktemp(suffix=".db")
        self.g = Grafo(self.ruta)

    def tearDown(self):
        for sufijo in ("", "-wal", "-shm"):
            if os.path.exists(self.ruta + sufijo):
                os.unlink(self.ruta + sufijo)

    def test_dedupe_y_busqueda(self):
        self.g.entidad("Gobierno", "organizacion", "Anuncio el aumento")
        self.g.entidad("gobierno", "organizacion", "Repite el anuncio")
        self.assertEqual(self.g.estadisticas()["entidades"], 1)
        self.g.entidad("Tarifa electrica", "tema", "Sube un 40 por ciento")
        self.g.arista("Gobierno", "Tarifa electrica", "afecta", "El gobierno aumento la tarifa")
        self.g.episodio("Los consumidores rechazan el aumento de la tarifa", 1, "twitter", "Ana")
        datos = self.g.buscar("tarifa")
        self.assertTrue(datos["entidades"])
        self.assertTrue(datos["hechos"])
        self.assertTrue(datos["episodios"])
        self.assertIn("Tarifa electrica", self.g.contexto("tarifa"))

    def test_arista_no_duplica_y_suma_peso(self):
        self.g.arista("A", "B", "afecta", "uno")
        self.g.arista("A", "B", "afecta", "dos")
        self.assertEqual(self.g.estadisticas()["aristas"], 1)

    def test_arista_ignora_mismo_nodo(self):
        self.g.arista("A", "a", "afecta", "x")
        self.assertEqual(self.g.estadisticas()["aristas"], 0)


class TestSimulacion(unittest.TestCase):
    def test_objetivo_cae_al_post_mas_votado(self):
        eventos = [
            {"id": "p1", "plataforma": "twitter", "texto": "uno", "likes": 1},
            {"id": "p2", "plataforma": "twitter", "texto": "dos", "likes": 9},
        ]
        self.assertEqual(simulacion._objetivo_valido("like", "no-existe", eventos,
                                                     "twitter"), "p2")
        self.assertEqual(simulacion._objetivo_valido("like", "p1", eventos, "twitter"),
                         "p1")
        self.assertEqual(simulacion._objetivo_valido("like", "p1", [], "twitter"), "")
        self.assertEqual(simulacion._objetivo_valido("publicar", "", eventos, "twitter"), "")

    def test_estadisticas(self):
        eventos = [
            {"accion": "publicar", "sentimiento": 0.8, "ronda": 1,
             "plataforma": "twitter", "agente": "Ana", "texto": "a", "tema": "tarifa"},
            {"accion": "like", "sentimiento": 0, "ronda": 1, "plataforma": "twitter",
             "agente": "Ana", "texto": ""},
            {"accion": "publicar", "sentimiento": -0.6, "ronda": 2,
             "plataforma": "reddit", "agente": "Beto", "texto": "b", "tema": "tarifa"},
        ]
        datos = simulacion.estadisticas(eventos)
        self.assertEqual(datos["acciones"], 3)
        self.assertEqual(datos["publicaciones"], 2)
        self.assertEqual(datos["positivas"], 1)
        self.assertEqual(datos["negativas"], 1)
        self.assertEqual(datos["por_plataforma"], {"twitter": 1, "reddit": 1})


class TestModoMasivo(unittest.TestCase):
    def test_reglas_producen_reacciones_variadas(self):
        import random
        rng = random.Random(11)
        gente = personas.generar_masivo("tarifa de la luz", "", 200,
                                        ("twitter", "reddit"), referentes=0, semilla=5)
        tendencia = [{"id": "p%05d" % i, "sentimiento": round(rng.uniform(-0.6, 0.6), 2),
                      "likes": 3, "reposteos": 1, "respuestas": 0, "dislikes": 0,
                      "accion": "publicar", "texto": "x", "plataforma": "twitter"}
                     for i in range(1, 9)]
        conteo = {}
        for persona in gente:
            for _ in range(2):
                accion = simulacion._regla(persona, "twitter", tendencia, rng, {},
                                           "tarifa de la luz")
                conteo[accion["accion"]] = conteo.get(accion["accion"], 0) + 1
        self.assertGreater(conteo.get("publicar", 0), 50)
        self.assertGreater(conteo.get("like", 0), 30)
        self.assertGreater(conteo.get("dislike", 0), 3)
        self.assertGreater(conteo.get("responder", 0), 10)

    def test_engagement_da_alcance(self):
        import random
        eventos = [{"accion": "publicar", "influye": 0.9, "likes": 0},
                   {"accion": "like", "influye": 0.9, "likes": 0}]
        simulacion._engagement(eventos, random.Random(3))
        self.assertGreater(eventos[0]["likes"], 10)
        self.assertEqual(eventos[1]["likes"], 0)

    def test_corrida_masiva_sin_llm(self):
        from mirofish.grafo import Grafo
        ruta = tempfile.mktemp(suffix=".db")
        g = Grafo(ruta)
        run = almacen.crear("tarifa masiva", n=150, rondas=2, modo="masivo",
                            turnos=4, llm_por_turno=0)
        try:
            gente = personas.generar_masivo("tarifa masiva", "", 150,
                                            ("twitter", "reddit"), referentes=0)
            cfg = simulacion.config("tarifa masiva", n=150, rondas=2, modo="masivo",
                                    turnos=4, llm_por_turno=0)
            r = simulacion.correr_masivo(run, "tarifa masiva", gente, g, cfg)
            self.assertGreater(r["total"], 50)
            guardados = almacen.eventos(run)
            self.assertEqual(len(guardados), r["total"])
            ids = [e["id"] for e in guardados]
            self.assertEqual(len(ids), len(set(ids)))
            acciones = {e["accion"] for e in guardados}
            self.assertIn("publicar", acciones)
            self.assertTrue(acciones & {"like", "dislike", "repostear", "responder"})
            self.assertGreater(almacen.contar_eventos(run), 0)
            pagina = almacen.eventos(run, limite=10, desde=0)
            self.assertEqual(len(pagina), 10)
            self.assertEqual(pagina[0]["id"], guardados[0]["id"])
        finally:
            import shutil
            shutil.rmtree(almacen.ruta(run), ignore_errors=True)
            for sufijo in ("", "-wal", "-shm"):
                if os.path.exists(ruta + sufijo):
                    os.unlink(ruta + sufijo)

    def test_estadisticas_no_explotan_con_miles(self):
        eventos = [{"accion": "publicar", "sentimiento": 0.1, "ronda": 1,
                    "plataforma": "twitter", "agente": "a%d" % (i % 400),
                    "texto": "x", "tema": "t"} for i in range(800)]
        datos = simulacion.estadisticas(eventos)
        self.assertEqual(datos["agentes_distintos"], 400)
        self.assertLessEqual(len(datos["por_agente"]), 15)


class TestPersonas(unittest.TestCase):
    def test_generacion_espontanea(self):
        gente = personas.generar_masivo("tarifa", "", 3, referentes=0, semilla=4)
        self.assertEqual(len(gente), 3)
        self.assertEqual(len({p["nombre"] for p in gente}), 3)
        self.assertTrue(all(p["perfiles"]["twitter"]["usuario"].startswith("@")
                            for p in gente))


class TestInforme(unittest.TestCase):
    def test_html_escapa_y_arma_listas(self):
        crudo = "## Resumen\n- uno\n- dos\n\nTexto <b>suelto</b>"
        salida = a_html(crudo, "prueba")
        self.assertIn("<h2>Resumen</h2>", salida)
        self.assertIn("<li>uno</li>", salida)
        self.assertIn("&lt;b&gt;suelto&lt;/b&gt;", salida)

    def test_fallback_sin_modelo(self):
        stats = simulacion.estadisticas([
            {"accion": "publicar", "sentimiento": -0.5, "ronda": 1,
             "plataforma": "twitter", "agente": "Ana", "texto": "x", "tema": "t"}])
        salida = _fallback("tema", stats)
        self.assertIn("## Prediccion", salida)
        self.assertIn("CONFIANZA", salida)


class TestRender(unittest.TestCase):
    def test_render_error_y_ok(self):
        self.assertIn("MiroFish", render_texto({"error": "fallo"}))
        salida = render_texto({"tema": "tarifa", "personas": [{"nombre": "Ana"}],
                               "semilla": {"entidades": ["a"], "hechos": ["b"]},
                               "estadisticas": {"acciones": 3, "sentimiento_promedio": 0.1},
                               "informe": "## Resumen\nok"})
        self.assertIn("Ana", salida)
        self.assertIn("Grafo: 1 entidades", salida)


class TestJsonTolerante(unittest.TestCase):
    def test_repara_comillas_y_comas(self):
        crudo = '{"a":1, "b":"dos",}'
        self.assertEqual(llm._parsear(crudo, None), {"a": 1, "b": "dos"})
        crudo2 = '{a:1, b:"dos"}'
        self.assertEqual(llm._parsear(crudo2, None), {"a": 1, "b": "dos"})

    def test_devuelve_defecto_si_no_hay_json(self):
        self.assertEqual(llm._parsear("no hay nada", {"x": 1}), {"x": 1})


class TestIntegracionLLM(unittest.TestCase):
    """Corre el pipeline real. Se saltea si no hay clave de NVIDIA."""

    @classmethod
    def setUpClass(cls):
        if not llm.disponible():
            raise unittest.SkipTest("sin LLM disponible")

    def test_simulacion_corta(self):
        import mirofish
        material = ("El gobierno anuncio un aumento del 40% en la tarifa de electricidad. "
                    "Las distribuidoras dicen que el ajuste es necesario. Las asociaciones "
                    "de consumidores rechazan el aumento y piden audiencias publicas.")
        r = mirofish.simular("aumento de la tarifa de electricidad", material=material,
                             n=2, rondas=1)
        self.assertNotIn("error", r, r.get("error"))
        self.assertTrue(r["run"])
        self.assertTrue(r["personas"])
        self.assertTrue(r["informe"].strip())
        self.assertGreater(r["semilla"]["estadisticas"]["episodios"], 0)
        eventos = mirofish.feed(r["run"])
        self.assertTrue(eventos)
        self.assertTrue(all(e.get("ronda") == 1 for e in eventos))
        estado = mirofish.estado(r["run"])
        self.assertEqual(estado["estado"], "listo")
        mirofish.borrar(r["run"])


if __name__ == "__main__":
    unittest.main()
