import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import puente


class FakeApi:
    def __init__(self, doc):
        self.doc = doc

    def kernels_output(self, ref, out, file_pattern=None, force=None, quiet=None):
        with open(os.path.join(out, "cifras.json"), "w", encoding="utf-8") as f:
            json.dump(self.doc, f)


def bueno():
    brazo = {"n": 188, "errores": 0, "MB": 1.5, "contexto": 4096, "anon_MB": 900.0, "archivo_MB": 1.0,
             "rss_MB": 2.0, "tok_s": 3.0, "sha256": "a" * 64, "sha_respuestas": "b" * 64,
             "llama_cpp": "b12939", "puntos": [0.0, 1.0, 0.5], "senuelo": [0, 1]}
    return {"version": 1, "brazos": {"base": brazo}, "fallos": 0, "segundos": 10}


def correr(doc):
    return puente.Puente(FakeApi(doc), None).cifras("usuario/sonda")


class TestCifras(unittest.TestCase):
    def test_valido_pasa(self):
        self.assertEqual(correr(bueno()), bueno())

    def test_nada_fuera_de_esquema_sale(self):
        cambios = [lambda d: d.update(nota="x"), lambda d: d.update(fallos="texto"),
                   lambda d: d["brazos"].update(otro=d["brazos"]["base"]),
                   lambda d: d["brazos"]["base"].update(respuestas={"a": "hola"}),
                   lambda d: d["brazos"]["base"].update(sha256="texto libre"),
                   lambda d: d["brazos"]["base"].update(llama_cpp="una frase"),
                   lambda d: d["brazos"]["base"].update(puntos=["hola"]),
                   lambda d: d["brazos"]["base"].update(puntos=[300.0]),
                   lambda d: d["brazos"]["base"].update(errores=True),
                   lambda d: d.update(brazos={})]
        for i, cambio in enumerate(cambios):
            doc = bueno()
            cambio(doc)
            with self.subTest(i), self.assertRaises(ValueError):
                correr(doc)


if __name__ == "__main__":
    unittest.main()
