import base64, json, os, sys, tempfile, unittest, zlib
from types import SimpleNamespace
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import puente


class TestLanzarCuadernos(unittest.TestCase):
    def lanzar(self, carga, salida="Kernel version 1 successfully pushed", codigo=0):
        crudo = base64.b64encode(zlib.compress(json.dumps(carga).encode())).decode()
        visto = {}

        def push(cmd, **k):
            with open(os.path.join(cmd[-1], "kernel-metadata.json"), encoding="utf-8") as f:
                visto.update(json.load(f))
            return SimpleNamespace(returncode=codigo, stdout=salida, stderr="")

        with tempfile.TemporaryDirectory() as d:
            ev = os.path.join(d, "ev.json")
            with open(ev, "w", encoding="utf-8") as f:
                json.dump({"inputs": {"carga": crudo}}, f)
            with mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": ev}), mock.patch.object(puente.subprocess, "run", push):
                r = puente.Puente(None, None).lanzar("usuario/cuaderno-nuevo")
        return r, visto

    def test_monta_solo_de_la_propia_cuenta(self):
        r, meta = self.lanzar({"codigo": "x=1", "cuadernos": ["llave-uno", "pesos-dos"]})
        self.assertTrue(r["ok"])
        self.assertEqual(r["n_cuadernos"], 2)
        self.assertEqual(meta["kernel_sources"], ["usuario/llave-uno", "usuario/pesos-dos"])
        self.assertTrue(meta["is_private"])

    def test_sin_cuadernos_sigue_igual(self):
        r, meta = self.lanzar({"codigo": "x=1"})
        self.assertTrue(r["ok"])
        self.assertEqual(meta["kernel_sources"], [])

    def test_rechaza_entradas_malas(self):
        for malo in (["otro/llave"], ["../llave"], "llave-uno", [1], ["a-b-c"] * 5, ["cuaderno-nuevo"], [None]):
            with self.subTest(malo=malo), self.assertRaisesRegex(ValueError, "cuadernos invalidos"):
                self.lanzar({"codigo": "x=1", "cuadernos": malo})

    def test_entrada_inexistente_es_falla_aunque_kaggle_salga_con_cero(self):
        for tipo in ("kernel", "dataset"):
            r, _ = self.lanzar({"codigo": "x=1", "cuadernos": ["no-existe"]},
                               f"The following are not valid {tipo} sources and could not be added to the kernel: ['u/no-existe']\nKernel version 3 successfully pushed")
            self.assertFalse(r["ok"])
            self.assertEqual(r["falla"], "entrada no valida")
            self.assertNotIn("no-existe", json.dumps(r))


if __name__ == "__main__":
    unittest.main()
