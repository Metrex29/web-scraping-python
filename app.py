"""Práctica de web scraping paso a paso, en el navegador.

Uso:  python app.py   ->  abre http://127.0.0.1:5000
"""
import os
import re
import subprocess
import sys
import threading
import unicodedata
import warnings
import webbrowser
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from flask import Flask, jsonify, request, send_from_directory

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

from scraper import BASE_LIBROS, CABECERAS, ESTRELLAS, MARCAS, descargar, leer_libro

CARPETA = Path(__file__).parent
DATOS = CARPETA / "datos"
DATOS.mkdir(exist_ok=True)
MERCADONA = "https://tienda.mercadona.es"

app = Flask(__name__, static_folder="web", static_url_path="")

memoria = {}  # páginas ya descargadas, para no repetir peticiones
estado = {"corriendo": False, "log": [], "resultado": None, "error": None}
cerrojo = threading.Lock()


def cuenta(serie):
    return {str(k): int(v) for k, v in serie.items()}


def normalizar(texto):
    sin_tildes = unicodedata.normalize("NFD", texto)
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn").lower().strip()


def sacar_marca(nombre):
    return next((m for m in MARCAS if m in nombre), "otra")


def peticion():
    return request.get_json(silent=True) or {}


@app.errorhandler(requests.RequestException)
def sin_conexion(_):
    return jsonify(error="No se ha podido conectar con la web. Revisa internet o usa los CSV de datos/."), 502


@app.get("/")
def inicio():
    return send_from_directory(app.static_folder, "index.html")


# ---------------------------------------------------------------- robots.txt

def cargar_robots():
    if "robots" not in memoria:
        r = requests.get(f"{MERCADONA}/robots.txt", headers=CABECERAS, timeout=20)
        r.raise_for_status()
        memoria["robots"] = r.text.strip()
    return memoria["robots"]


def reglas_robots():
    """Reglas Allow/Disallow del bloque 'User-agent: *', en el orden del archivo."""
    reglas, aplica = [], False
    for linea in cargar_robots().splitlines():
        linea = linea.split("#")[0].strip()
        if ":" not in linea:
            continue
        campo, valor = (p.strip() for p in linea.split(":", 1))
        campo = campo.lower()
        if campo == "user-agent":
            aplica = valor == "*"
        elif aplica and campo in ("allow", "disallow") and valor:
            reglas.append((campo, valor))
    return reglas


def comprobar_ruta(ruta):
    """Gana la regla más específica (la más larga); si empatan, gana Allow."""
    mejor = None
    for campo, patron in reglas_robots():
        exacta = patron.endswith("$")
        base = patron[:-1] if exacta else patron
        if (ruta == base) if exacta else ruta.startswith(base):
            clave = (len(base), campo == "allow")
            if mejor is None or clave > mejor[0]:
                mejor = (clave, campo, patron)
    if mejor is None:
        return True, "Ninguna regla se aplica"
    return mejor[1] == "allow", f"{mejor[1].capitalize()}: {mejor[2]}"


@app.get("/api/robots")
def api_robots():
    return jsonify(texto=cargar_robots())


@app.post("/api/robots/comprobar")
def api_robots_comprobar():
    ruta = peticion().get("ruta", "")
    if not ruta.startswith("/"):
        return jsonify(error="Ruta no válida."), 400
    permitido, regla = comprobar_ruta(ruta)
    return jsonify(permitido=permitido, regla=regla)


# ---------------------------------------------------------------- Mercadona

def cargar_catalogo():
    if "catalogo" not in memoria:
        r = requests.get(f"{MERCADONA}/sitemap.xml", headers=CABECERAS, timeout=30)
        r.raise_for_status()
        urls = [loc.text for loc in BeautifulSoup(r.text, "html.parser").find_all("loc")]
        filas = []
        for u in urls:
            if "/product/" in u:
                nombre = u.rsplit("/", 1)[1].replace("-", " ")
                filas.append({"nombre": nombre, "marca": sacar_marca(nombre)})
        memoria["catalogo"] = pd.DataFrame(filas)
        memoria["sitemap"] = {"codigo": r.status_code, "tamano": len(r.text),
                              "urls": len(urls), "xml": r.text[:800]}
    return memoria["catalogo"]


@app.get("/api/sitemap")
def api_sitemap():
    catalogo = cargar_catalogo()
    s = memoria["sitemap"]
    return jsonify(
        metricas=[["Código", s["codigo"]],
                  ["Tamaño", f"{s['tamano']:,} caracteres".replace(",", ".")],
                  ["Páginas en el archivo", s["urls"]],
                  ["Páginas de producto", len(catalogo)]],
        texto=s["xml"].strip() + "\n…")


@app.post("/api/contar")
def api_contar():
    palabra = normalizar(peticion().get("palabra", ""))
    if len(palabra) < 2:
        return jsonify(error="Escribe una palabra de al menos 2 letras."), 400
    catalogo = cargar_catalogo()
    coinciden = catalogo[catalogo["nombre"].str.contains(palabra, regex=False)]
    if coinciden.empty:
        return jsonify(metricas=[["Productos", 0]],
                       nota="No hay ningún producto con esa palabra. Prueba con otra.")
    return jsonify(
        metricas=[[f"Productos con «{palabra}»", len(coinciden)],
                  ["Del catálogo", f"{len(coinciden) / len(catalogo) * 100:.1f} %".replace(".", ",")]],
        barras=[{"titulo": "Por marca", "datos": cuenta(coinciden["marca"].value_counts())}],
        texto="\n".join(coinciden["nombre"].head(8)))


# ---------------------------------------------------------------- Libros

def cargar_pagina_libros():
    if "libros" not in memoria:
        r = requests.get(BASE_LIBROS, headers=CABECERAS, timeout=20)
        r.raise_for_status()
        r.encoding = "utf-8"
        memoria["libros"] = r
    return memoria["libros"]


def cargar_categorias():
    if "categorias" not in memoria:
        portada = descargar(BASE_LIBROS)
        memoria["categorias"] = {a.text.strip(): urljoin(BASE_LIBROS, a["href"])
                                 for a in portada.select(".side_categories ul li ul li a")}
    return memoria["categorias"]


@app.get("/api/libros/pedir")
def api_libros_pedir():
    r = cargar_pagina_libros()
    soup = BeautifulSoup(r.text, "html.parser")
    tarjeta = soup.select_one("article.product_pod")
    return jsonify(
        metricas=[["Código", r.status_code],
                  ["Tamaño", f"{len(r.text):,} caracteres".replace(",", ".")],
                  ["Libros en la página", len(soup.select("article.product_pod"))]],
        html=tarjeta.prettify(),
        libro=leer_libro(tarjeta, ""))


# Cada reto: el selector de referencia y cómo se lee el valor de cada elemento
RETOS = {
    "titulos": {"ref": "article.product_pod h3 a", "que": "títulos",
                "valor": lambda e: e.get("title", "")},
    "precios": {"ref": "article.product_pod .price_color", "que": "precios",
                "valor": lambda e: e.get_text(strip=True)},
    "estrellas": {"ref": "article.product_pod .star-rating", "que": "puntuaciones",
                  "valor": lambda e: str(ESTRELLAS.get(
                      next((c for c in e.get("class", []) if c != "star-rating"), ""), "?")) + " estrellas"},
    "stock": {"ref": "article.product_pod .availability", "que": "estados de stock",
              "valor": lambda e: e.get_text(strip=True)},
}


def texto_de(e):
    return (e.get("title") or e.get_text(strip=True) or f"<{e.name}>")[:70]


@app.post("/api/libros/selector")
def api_libros_selector():
    datos = peticion()
    reto = RETOS.get(datos.get("reto"))
    selector = (datos.get("selector") or "").strip()
    if not reto:
        return jsonify(error="Ese reto no existe."), 404
    if not selector:
        return jsonify(error="Escribe un selector."), 400

    soup = BeautifulSoup(cargar_pagina_libros().text, "html.parser")
    try:
        elegidos = soup.select(selector)
    except Exception:
        return jsonify(ok=False, n=0, ejemplos=[],
                       mensaje="Ese selector no es válido. Revisa que no falte ningún carácter.")
    referencia = soup.select(reto["ref"])
    n, esperado = len(elegidos), len(referencia)

    if {id(e) for e in elegidos} == {id(e) for e in referencia}:
        return jsonify(ok=True, n=n, esperado=esperado,
                       mensaje=f"Correcto: encuentra {n} {reto['que']}, uno por libro.",
                       ejemplos=[reto["valor"](e) for e in elegidos[:3]])
    if n == 0:
        mensaje = "No encuentra nada. Mira el HTML de arriba: ¿has copiado bien el nombre? Las clases llevan un punto delante."
    elif n > esperado:
        mensaje = f"Encuentra {n} elementos y necesitamos {esperado}, uno por libro. Tu selector es demasiado general."
    elif n < esperado:
        mensaje = f"Solo encuentra {n} y necesitamos {esperado}, uno por libro. Tu selector es demasiado concreto."
    else:
        mensaje = f"Encuentra {n} elementos, pero no son los que buscamos. Mira qué texto tiene cada uno."
    return jsonify(ok=False, n=n, esperado=esperado, mensaje=mensaje,
                   ejemplos=[texto_de(e) for e in elegidos[:3]])


@app.get("/api/libros/categorias")
def api_libros_categorias():
    return jsonify(sorted(cargar_categorias()))


@app.post("/api/libros/pagina")
def api_libros_pagina():
    datos = peticion()
    categoria = datos.get("categoria", "")
    url = datos.get("url") or cargar_categorias().get(categoria)
    if not url or not url.startswith(BASE_LIBROS):
        return jsonify(error="Elige una categoría de la lista."), 400
    pagina = descargar(url)
    libros = [leer_libro(t, categoria) for t in pagina.select("article.product_pod")]
    siguiente = pagina.select_one("li.next a")
    return jsonify(url=url, libros=libros,
                   siguiente=urljoin(url, siguiente["href"]) if siguiente else None)


# ---------------------------------------------------------------- Bot

@app.get("/api/bot/requests")
def api_bot_requests():
    pagina = descargar("https://quotes.toscrape.com/js/")
    return jsonify(metricas=[["Frases encontradas", len(pagina.select(".quote"))],
                             ["Tamaño del HTML", f"{len(str(pagina)):,} caracteres".replace(",", ".")]])


def ejecutar_bot():
    def log(linea):
        with cerrojo:
            estado["log"].append(linea)

    resultado, error = None, None
    try:
        entorno = dict(os.environ, PYTHONIOENCODING="utf-8")
        proceso = subprocess.Popen([sys.executable, "bot_playwright.py"], cwd=CARPETA,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", env=entorno)
        ultima = ""
        for linea in proceso.stdout:
            log(linea.rstrip())
            if linea.strip() and not linea.startswith(" "):
                ultima = linea.strip()
        if proceso.wait() != 0:
            raise RuntimeError(f"El bot ha fallado: {ultima[:200]}\n"
                               "Si es la primera vez, instala el navegador: python -m playwright install chromium")
        df = pd.read_csv(DATOS / "frases.csv")
        resultado = {"metricas": [["Frases", len(df)], ["Páginas", int(df["pagina"].max())]],
                     "frases": df[["frase", "autor"]].head(5).to_dict("records")}
    except Exception as e:
        error = str(e)
    with cerrojo:
        estado.update(corriendo=False, resultado=resultado, error=error)


@app.post("/api/bot/lanzar")
def api_bot_lanzar():
    with cerrojo:
        if estado["corriendo"]:
            return jsonify(error="El bot ya está en marcha."), 409
        estado.update(corriendo=True, log=[], resultado=None, error=None)
    threading.Thread(target=ejecutar_bot, daemon=True).start()
    return jsonify(ok=True)


@app.get("/api/estado")
def api_estado():
    with cerrojo:
        return jsonify(estado)


if __name__ == "__main__":
    puerto = int(os.environ.get("PUERTO", "5000"))
    direccion = f"http://127.0.0.1:{puerto}"
    print(f"Abre {direccion}")
    if not os.environ.get("NO_ABRIR"):
        threading.Timer(1.0, lambda: webbrowser.open(direccion)).start()
    try:
        app.run(host="127.0.0.1", port=puerto, debug=False, threaded=True)
    except OSError:
        print(f"No se puede usar el puerto {puerto}: ya hay algo en marcha ahi. "
              "Cierra la otra ventana de la practica y vuelve a probar.")
