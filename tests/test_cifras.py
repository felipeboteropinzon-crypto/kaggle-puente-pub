"""El esquema de `cifras` no deja pasar texto."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import puente  # noqa: E402

B = {"n": 148, "errores": 0, "MB": 3427, "contexto": 4096, "anon_MB": 1424, "archivo_MB": 3443, "rss_MB": 4853, "tok_s": 9.1,
     "sha256": "a" * 64, "sha_respuestas": "b" * 64, "llama_cpp": "b13400", "puntos": [1.0, 0.25, 0.0], "senuelo": [0, 1]}
OK = {"version": 1, "brazos": {"base": B}, "fallos": 0, "segundos": 900}


class Cifras(unittest.TestCase):
    def test_pasa_lo_valido(self):
        self.assertEqual(puente.validar_cifras(copy.deepcopy(OK)), OK)

    def test_rechaza_texto_y_campos_de_mas(self):
        cambios = [("llama_cpp", "hola mundo"), ("sha256", "texto del examen"), ("puntos", ["respuesta"]), ("puntos", [0.33]), ("n", True),
                   ("tok_s", float("nan")), ("MB", "3427"), ("extra", "x"), ("senuelo", "0101"), ("errores", -1)]
        for c, v in cambios:
            d = copy.deepcopy(OK)
            d["brazos"]["base"][c] = v
            with self.assertRaises(ValueError, msg=c):
                puente.validar_cifras(d)
        for d in ({**OK, "nota": "x"}, {**OK, "brazos": {"Una frase": B}}, [], {**OK, "version": True}):
            with self.assertRaises(ValueError):
                puente.validar_cifras(d)


if __name__ == "__main__":
    unittest.main()
