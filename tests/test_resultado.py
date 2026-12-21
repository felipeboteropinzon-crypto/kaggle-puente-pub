import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import puente


class FakeApi:
    def __init__(self, contenido):
        self.contenido = contenido

    def kernels_output(self, ref, out, file_pattern=None, force=None, quiet=None):
        with open(os.path.join(out, "resumen.json"), "w", encoding="utf-8") as f:
            f.write(self.contenido)


def correr(contenido):
    return puente.Puente(FakeApi(contenido), None).resultado("usuario/sonda-gpu-21dic")


class TestResultado(unittest.TestCase):
    def test_resumen_valido_pasa(self):
        r = correr(json.dumps({"tipo": "sonda-gpu", "gpu_detectada": True, "cuda_disponible": True,
                               "sin_datos": True, "version_python": "3.11"}))
        self.assertEqual(r["gpu_detectada"], True)

    def test_texto_libre_se_rechaza(self):
        with self.assertRaises(ValueError):
            correr(json.dumps({"tipo": "sonda-gpu", "gpu_detectada": True, "cuda_disponible": True,
                               "sin_datos": True, "version_python": "3.11", "nota": "texto libre"}))

    def test_texto_libre_en_version_python_se_rechaza(self):
        with self.assertRaises(ValueError):
            correr(json.dumps({"tipo": "sonda-gpu", "gpu_detectada": True, "cuda_disponible": True,
                               "sin_datos": True, "version_python": "clave-x"}))

    def test_tipo_incorrecto_se_rechaza(self):
        with self.assertRaises(ValueError):
            correr(json.dumps({"tipo": "otra", "gpu_detectada": True, "cuda_disponible": True,
                               "sin_datos": True, "version_python": "3.11"}))


if __name__ == "__main__":
    unittest.main()
