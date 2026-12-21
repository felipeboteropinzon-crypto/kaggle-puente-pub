import hashlib, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import puente


class Fila:
    def __init__(self, name):
        self.name = name


class Lista:
    def __init__(self, names):
        self.files = [Fila(n) for n in names]


class FakeApi:
    def __init__(self, names):
        self.names = names

    def dataset_list_files(self, ref):
        return Lista(self.names)


def huella(n):
    return hashlib.sha256(n.encode("utf-8")).hexdigest()[:12]


class TestConjunto(unittest.TestCase):
    def test_todos_presentes(self):
        nombres = ["a.m4a", "b.m4a"]
        r = puente.Puente(FakeApi(nombres), None).conjunto("u/x", [huella("a.m4a"), huella("b.m4a")])
        self.assertTrue(r["ok"])
        self.assertEqual(r["coinciden"], 2)

    def test_falta_uno(self):
        r = puente.Puente(FakeApi(["a.m4a"]), None).conjunto("u/x", [huella("a.m4a"), huella("b.m4a")])
        self.assertFalse(r["ok"])
        self.assertEqual(r["coinciden"], 1)

    def test_no_imprime_nombres(self):
        r = puente.Puente(FakeApi(["a.m4a"]), None).conjunto("u/x", [huella("a.m4a")])
        self.assertNotIn("a.m4a", str(r))

    def test_huellas_invalidas_se_rechazan(self):
        with self.assertRaises(ValueError):
            puente.Puente(FakeApi(["a.m4a"]), None).conjunto("u/x", ["no-hex"])

    def test_lista_vacia_no_da_ok(self):
        with self.assertRaises(ValueError):
            puente.Puente(FakeApi(["a.m4a"]), None).conjunto("u/x", [])

    def test_mas_de_200_se_rechaza(self):
        with self.assertRaises(ValueError):
            puente.Puente(FakeApi(["a.m4a"]), None).conjunto("u/x", [huella(str(i)) for i in range(201)])


if __name__ == "__main__":
    unittest.main()


class TestConjuntoNombreBase(unittest.TestCase):
    def test_carpeta_no_impide_coincidir(self):
        esperado = [huella("AUDIO-2026-12-08-05-29-55.m4a")]
        r = puente.Puente(api=FakeApi(["carpeta/AUDIO-2026-12-08-05-29-55.m4a"]), cliente=None).conjunto("usuario/x", esperado)
        self.assertEqual(r["coinciden_por_nombre_base"], 1)
        self.assertTrue(r["ok"])
        self.assertEqual(r["coinciden_por_ruta"], 0)
