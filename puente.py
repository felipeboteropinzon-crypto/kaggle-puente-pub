"""Puente mínimo a Kaggle por GitHub Actions. Lanzado solo a mano y solo por el dueño.

Repositorio PÚBLICO: el registro solo muestra estados, horas de cuota, versiones y resultados CIFRADOS.
Nunca imprime la llave, el usuario de Kaggle (sale como @usuario), código, nombres de archivos ni registros.

Operaciones (en `ref` va solo el nombre del cuaderno, sin usuario):
  cuota                  horas de GPU usadas y fecha de renovación
  estado REF [V]         estado de la última versión (o de la versión V)
  versiones REF A B      estado de las versiones A..B (máximo 40)
  cancelar REF "28,30"   cancela esas versiones si están en cola o corriendo
  lanzar REF             sube como cuaderno PRIVADO el código que llega en la entrada `carga`
                         (base64 de zlib de un JSON {codigo, conjuntos, cuadernos, gpu}); no se guarda ni se imprime
  sobre REF PARTE        parte del resultado CIFRADO (sobre.json) de la última corrida
  conjunto REF           verifica huellas de archivos esperados (carga: {huellas:[...]}), sin nombres
  cifras REF             cifras.json de la última corrida: solo números y huellas, con esquema fijo
  resultado REF          resumen.json de la última corrida, solo con claves y tipos fijos (sin texto libre)
"""
import base64, hashlib, json, os, re, subprocess, sys, tempfile, zlib

REF_OK = re.compile(r"^[A-Za-z0-9_-]{1,64}/[A-Za-z0-9_.-]{1,100}$")
MAX_VERSIONES = 40
AVISO_CUOTA = "Kaggle da 30 h de GPU por semana: disponible = 30 h menos las usadas."


def secretos():
    return [v for k in ("KAGGLE_API_TOKEN", "KAGGLE_KEY") if (v := os.environ.get(k)) and len(v) >= 6]


USUARIO = []  # dueño de la cuenta de Kaggle, resuelto en ejecución y tapado en todo lo que se imprime


def tapar(texto):
    for s in secretos():
        texto = texto.replace(s, "***")
    for u in USUARIO:
        texto = re.sub(r"(?<![A-Za-z0-9_-])" + re.escape(u) + r"(?![A-Za-z0-9_-])", "@usuario", texto, flags=re.I)
    return texto


def resolver_usuario(api):
    """Usuario de la cuenta de la llave: de la configuración, o de sus cuadernos o conjuntos propios."""
    if USUARIO:
        return USUARIO[0]
    candidatos = []
    try:
        candidatos.append(api.get_config_value("username"))
    except Exception:
        pass
    for listar in (lambda: api.kernels_list(mine=True, page_size=1), lambda: api.dataset_list(mine=True)):
        if any(candidatos):
            break
        try:
            lista = listar() or []
            candidatos.append((getattr(lista[0], "ref", "") or "").split("/")[0] if lista else "")
        except Exception:
            pass
    dueno = next((c for c in candidatos if c), "")
    if dueno:
        USUARIO.append(dueno)
    return dueno


def completar_ref(api, ref):
    """En `ref` va SOLO el nombre del cuaderno o conjunto (sin usuario), para que el usuario no salga en el
    registro público (el bloque env del paso lo imprimiría). El usuario se toma de la cuenta de la llave."""
    if not ref:
        return ref
    if "/" in ref:
        raise ValueError("pon solo el nombre sin usuario")
    dueno = resolver_usuario(api)
    if not dueno:
        raise ValueError("no se pudo saber el usuario")
    return dueno + "/" + ref


def ref_valida(ref):
    if not REF_OK.match(ref or ""):
        raise ValueError("ref inválida: debe ser usuario/cuaderno")
    return ref.split("/")


def leer_carga():
    """Entrada `carga` leída del archivo del evento (no del entorno: lo del entorno sale en el registro)."""
    ruta = os.environ.get("GITHUB_EVENT_PATH", "")
    if not ruta or not os.path.isfile(ruta):
        return ""
    return str((json.load(open(ruta, encoding="utf-8")).get("inputs") or {}).get("carga", "") or "")


def etiqueta(v):
    v = str(v).strip()
    if not v.isdigit():
        raise ValueError("la versión debe ser un número")
    return f"v{v}"


ENTEROS = ("n", "errores", "MB", "contexto", "anon_MB", "archivo_MB", "rss_MB")


def validar_cifras(d):
    def entero(x, tope=10 ** 6):
        return type(x) is int and 0 <= x <= tope

    def malo():
        raise ValueError("cifras fuera de esquema")
    if type(d) is not dict or set(d) != {"version", "brazos", "fallos", "segundos"} or type(d["brazos"]) is not dict:
        malo()
    if d["version"] != 1 or not entero(d["version"]) or not entero(d["fallos"], 100) or not entero(d["segundos"]) or len(d["brazos"]) > 6:
        malo()
    for k, b in d["brazos"].items():
        if not re.fullmatch(r"[a-z0-9_]{1,24}", k) or type(b) is not dict:
            malo()
        if set(b) != {*ENTEROS, "tok_s", "sha256", "sha_respuestas", "llama_cpp", "puntos", "senuelo"} or not all(entero(b[c]) for c in ENTEROS):
            malo()
        if type(b["tok_s"]) is not float or not 0 <= b["tok_s"] < 10000:
            malo()
        if not all(type(b[c]) is str and re.fullmatch(r"[0-9a-f]{64}", b[c]) for c in ("sha256", "sha_respuestas")):
            malo()
        if type(b["llama_cpp"]) is not str or not re.fullmatch(r"(b\d{4,6})?", b["llama_cpp"]):
            malo()
        for c in ("puntos", "senuelo"):
            if type(b[c]) is not list or len(b[c]) > 600 or not all(type(x) in (int, float) and x in (0, 0.25, 0.5, 0.75, 1) for x in b[c]):
                malo()
    return d


class Puente:
    def __init__(self, api, cliente):
        self.api, self.k = api, cliente

    def _t(self):
        from kagglesdk.kernels.types import kernels_api_service as t
        return t

    def cuota(self):
        t = self._t()
        r = self.k.kernels.kernels_api_client.get_accelerator_quota_statistics(
            t.ApiGetAcceleratorQuotaStatisticsRequest())
        usado = getattr(getattr(r, "gpu_quota", None), "time_used", None)
        horas = round(usado.total_seconds() / 3600, 2) if hasattr(usado, "total_seconds") else None
        return {"gpu_horas_usadas": horas, "renueva_utc": str(getattr(r, "quota_refresh_time", "")),
                "nota": AVISO_CUOTA}

    def estado(self, ref, version=""):
        t = self._t()
        u, s = ref_valida(ref)
        r = t.ApiGetKernelSessionStatusRequest()
        r.user_name, r.kernel_slug = u, s
        if version:
            r.version_label = etiqueta(version)
        resp = self.k.kernels.kernels_api_client.get_kernel_session_status(r)
        st = getattr(resp, "status", None)
        fallo = getattr(resp, "failure_message", "") or ""
        return {"estado": getattr(st, "name", str(st)), "hay_mensaje_de_fallo": bool(fallo)}

    def versiones(self, ref, a, b):
        a, b = int(a), int(b)
        if a < 1 or b < a or b - a + 1 > MAX_VERSIONES:
            raise ValueError(f"rango inválido (máximo {MAX_VERSIONES} versiones)")
        filas = []
        for v in range(a, b + 1):
            try:
                filas.append({"version": v, **self.estado(ref, v)})
            except Exception as e:
                filas.append({"version": v, "error": type(e).__name__})
        return filas

    def id_sesion(self, ref, version):
        """Id de la sesión (scriptVersionId) de una versión. La API pública no lo da directo;
        la descarga de salidas responde con una redirección cuya ruta lo lleva (13 dic 2026)."""
        import requests
        from urllib.parse import urlsplit
        u, s = ref_valida(ref)
        r = requests.post("https://api.kaggle.com/v1/kernels.KernelsApiService/DownloadKernelOutput",
                          json={"ownerSlug": u, "kernelSlug": s, "versionNumber": int(etiqueta(version)[1:])},
                          headers={"Authorization": "Bearer " + secretos()[0],
                                   "Content-Type": "application/json"},
                          timeout=40, allow_redirects=False)
        ids = sorted(set(re.findall(r"\d{6,}", urlsplit(r.headers.get("Location") or "").path)))
        if r.status_code not in (301, 302, 303, 307, 308) or len(ids) != 1:
            raise ValueError("no se pudo leer el id de sesión de esa versión")
        return int(ids[0])

    def cancelar(self, ref, versiones):
        """Cancela solo versiones en QUEUED o RUNNING, una por una, y vuelve a leer su estado."""
        t = self._t()
        lista = [x.strip() for x in str(versiones).split(",") if x.strip()]
        if not lista or len(lista) > 20:
            raise ValueError("indica de 1 a 20 versiones separadas por coma")
        filas = []
        for v in lista:
            fila = {"version": int(etiqueta(v)[1:])}
            try:
                antes = self.estado(ref, v)["estado"]
                fila["antes"] = antes
                if antes not in ("QUEUED", "RUNNING"):
                    fila["accion"] = "no se toca: no está en cola ni corriendo"
                else:
                    sid = self.id_sesion(ref, v)
                    fila["id_sesion"] = sid
                    r = t.ApiCancelKernelSessionRequest()
                    r.kernel_session_id = sid
                    resp = self.k.kernels.kernels_api_client.cancel_kernel_session(r)
                    fila["mensaje_kaggle"] = getattr(resp, "error_message", "") or ""
                    fila["despues"] = self.estado(ref, v)["estado"]
            except Exception as e:
                fila["error"] = type(e).__name__
            filas.append(fila)
        return filas

    def sobre(self, ref, parte):
        """Entrega por partes el sobre.json CIFRADO de la salida (solo base64 de un cifrado; sin llave no se lee)."""
        ref_valida(ref)
        parte = int(etiqueta(parte or "0")[1:])
        out = tempfile.mkdtemp()
        self.api.kernels_output(ref, out, file_pattern=r"sobre\.json$", force=True, quiet=True)
        ruta = next((os.path.join(r, n) for r, _, ns in os.walk(out) for n in ns if n == "sobre.json"), None)
        if not ruta or os.path.getsize(ruta) > 2 * 1024 * 1024:
            raise ValueError("no hay sobre")
        s = json.load(open(ruta, encoding="utf-8"))
        texto = json.dumps({k: s[k] for k in ("version", "sha256_llave_publica", "sha256_claro", "clave", "iv", "cifrado")})
        if not re.fullmatch(r'[{}":, A-Za-z0-9_+/=]+', texto):
            raise ValueError("sobre con caracteres no esperados")
        TAM = 24000
        import hashlib
        return {"partes": -(-len(texto) // TAM), "parte": parte, "sha256_texto": hashlib.sha256(texto.encode()).hexdigest(), "texto": texto[parte * TAM:(parte + 1) * TAM]}


    def cifras(self, ref):
        """Lee cifras.json. Esquema cerrado: números acotados, huellas hex y nombres cortos de brazo. Cualquier otra
        cosa se rechaza entera: por aquí no puede salir texto del examen ni de las respuestas."""
        ref_valida(ref)
        out = tempfile.mkdtemp()
        self.api.kernels_output(ref, out, file_pattern=r"cifras\.json$", force=True, quiet=True)
        ruta = next((os.path.join(r, n) for r, _, ns in os.walk(out) for n in ns if n == "cifras.json"), None)
        if not ruta or os.path.getsize(ruta) > 60000:
            raise ValueError("no hay cifras")
        with open(ruta, encoding="utf-8") as f:
            return validar_cifras(json.load(f))

    def resultado(self, ref):
        """Lee resumen.json de la última versión. Solo se aceptan claves y tipos fijos (booleanos, enteros
        cortos o valores de una lista): nada de texto libre, para que el registro público no lleve datos."""
        ref_valida(ref)
        out = tempfile.mkdtemp()
        self.api.kernels_output(ref, out, file_pattern=r"resumen\.json$", force=True, quiet=True)
        ruta = next((os.path.join(r, n) for r, _, ns in os.walk(out) for n in ns if n == "resumen.json"), None)
        if not ruta or os.path.getsize(ruta) > 4096:
            raise ValueError("no hay resumen")
        with open(ruta, encoding="utf-8") as f:
            r = json.load(f)
        esquema = {"tipo": (str, ("sonda-gpu",)), "gpu_detectada": (bool, None), "cuda_disponible": (bool, None),
                   "sin_datos": (bool, None), "version_python": (str, None)}
        limpio = {}
        for k, (tipo, valores) in esquema.items():
            v = r.get(k)
            if not isinstance(v, tipo) or (valores and v not in valores):
                raise ValueError("resumen fuera de esquema")
            if k == "version_python" and not re.fullmatch(r"\d{1,2}\.\d{1,2}(\.\d{1,3})?", v):
                raise ValueError("resumen fuera de esquema")
            limpio[k] = v
        if set(r) - set(esquema):
            raise ValueError("resumen con claves no permitidas")
        return limpio


    def conjunto(self, ref, esperados):
        """Solo lectura: comprueba que el conjunto contiene los archivos esperados, comparando huellas
        truncadas (sha256 del NOMBRE, 12 caracteres). Nunca imprime nombres ni contenido."""
        ref_valida(ref)
        try:
            lista = self.api.dataset_list_files(ref, page_size=200)
        except TypeError:
            lista = self.api.dataset_list_files(ref)
        nombres = [getattr(f, "name", "") or "" for f in (getattr(lista, "files", None) or [])]
        if not nombres:
            raise ValueError("conjunto vacio o inaccesible")
        if not isinstance(esperados, list) or not esperados or len(esperados) > 200 or not all(
                isinstance(x, str) and re.fullmatch(r"[0-9a-f]{12}", x) for x in esperados):
            raise ValueError("huellas esperadas invalidas")
        def huellas(nombres_):
            return {hashlib.sha256(n.encode("utf-8")).hexdigest()[:12] for n in nombres_}
        esperados = sorted(set(esperados))
        ruta = sum(1 for x in esperados if x in huellas(nombres))
        base = sum(1 for x in esperados if x in huellas([n.rsplit("/", 1)[-1] for n in nombres]))
        coinciden = max(ruta, base)
        return {"archivos_en_conjunto": len(nombres), "esperados": len(esperados), "coinciden": coinciden,
                "coinciden_por_ruta": ruta, "coinciden_por_nombre_base": base,
                "ok": coinciden == len(esperados)}


    def lanzar(self, ref):
        """Sube como cuaderno PRIVADO (o versión nueva) el código de la entrada `carga`. Solo imprime huellas."""
        usuario, slug = ref_valida(ref)
        if not re.fullmatch(r"[a-z0-9-]{3,50}", slug):
            raise ValueError("nombre invalido")
        crudo = leer_carga()
        if not crudo or len(crudo) > 60000:
            raise ValueError("falta la carga")
        c = json.loads(zlib.decompress(base64.b64decode(crudo)).decode("utf-8"))
        codigo, conjuntos, gpu = c.get("codigo"), c.get("conjuntos") or [], bool(c.get("gpu"))
        if not isinstance(codigo, str) or not codigo.strip():
            raise ValueError("carga sin codigo")
        if not isinstance(conjuntos, list) or not all(isinstance(x, str) and re.fullmatch(r"[a-z0-9-]{3,60}", x) for x in conjuntos):
            raise ValueError("conjuntos invalidos")
        # cuadernos de entrada: solo nombres cortos, siempre de la PROPIA cuenta (nunca "otro/cuaderno")
        cuadernos = c.get("cuadernos") or []
        if not isinstance(cuadernos, list) or len(cuadernos) > 4 or not all(
                isinstance(x, str) and re.fullmatch(r"[a-z0-9-]{3,60}", x) for x in cuadernos) or slug in cuadernos:
            raise ValueError("cuadernos invalidos")
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "codigo.py"), "w", encoding="utf-8") as f:
            f.write(codigo)
        meta = {"id": ref, "title": slug, "code_file": "codigo.py", "language": "python", "kernel_type": "script",
                "is_private": True, "enable_gpu": gpu, "enable_tpu": False, "enable_internet": True,
                "dataset_sources": [f"{usuario}/{x}" for x in conjuntos], "competition_sources": [],
                "kernel_sources": [f"{usuario}/{x}" for x in cuadernos]}
        with open(os.path.join(d, "kernel-metadata.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f)
        sube = subprocess.run(["kaggle", "kernels", "push", "-p", d], capture_output=True, text=True, timeout=300)
        m = re.search(r"version\s+(\d+)", sube.stdout or "", re.I)
        err = (sube.stderr or "") + (sube.stdout or "")
        # El código de salida no basta: Kaggle sale con 0 aunque rechace la subida ("Kernel push error") o aunque
        # descarte una entrada que no existe. Y el texto de ÉXITO lleva nombre y versión: ahí no se buscan códigos.
        falla = ""
        if sube.returncode != 0 or not m or re.search(r"kernel push error", err, re.I):
            falla = "403" if "403" in err else ("no encontrado" if "not found" in err.lower() else "otro")
        elif re.search(r"not valid \w+ sources", err, re.I):
            falla = "entrada no valida"
        return {"ok": not falla, "version_nueva": int(m.group(1)) if m else None, "falla": falla,
                "sha256_codigo": hashlib.sha256(codigo.encode("utf-8")).hexdigest(), "gpu": gpu, "n_conjuntos": len(conjuntos),
                "n_cuadernos": len(cuadernos)}


def main():
    op = os.environ.get("OPERACION", "").strip()
    ref = os.environ.get("REF", "").strip()
    va, vb = os.environ.get("VERSION_A", "").strip(), os.environ.get("VERSION_B", "").strip()
    if not secretos():
        print("Falta el secreto KAGGLE_API_TOKEN en este repositorio: no se consulta nada.")
        return 2
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as k:
        p = Puente(api, k)
        try:
            if not resolver_usuario(api):
                raise ValueError("no se pudo saber el usuario")
            ref = completar_ref(api, ref)
            if op == "cuota":
                res = p.cuota()
            elif op == "estado":
                res = p.estado(ref, va)
            elif op == "versiones":
                res = p.versiones(ref, va, vb)
            elif op == "cancelar":
                res = p.cancelar(ref, va)
            elif op == "lanzar":
                res = p.lanzar(ref)
            elif op == "sobre":
                res = p.sobre(ref, va)
            elif op == "cifras":
                res = p.cifras(ref)
            elif op == "resultado":
                res = p.resultado(ref)
            elif op == "conjunto":
                c = json.loads(zlib.decompress(base64.b64decode(leer_carga())).decode("utf-8"))
                res = p.conjunto(ref, c.get("huellas") or [])
            else:
                raise ValueError("operación desconocida")
            # un lanzamiento fallido también falla por fuera: el flujo queda en rojo
            doc = {"operacion": op, "ref": ref, "ok": not (op == "lanzar" and not res["ok"]), "resultado": res}
        except Exception as e:
            doc = {"operacion": op, "ref": ref, "ok": False, "error": type(e).__name__}
            if type(e) is ValueError and re.fullmatch(r"[a-záéíóúñ ]{1,80}", str(e)):
                doc["detalle"] = str(e)
    texto = tapar(json.dumps(doc, ensure_ascii=False, indent=2, default=str))
    print("PUENTE_RESULTADO_INICIO")
    print(texto[:30000])
    print("PUENTE_RESULTADO_FIN")
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
