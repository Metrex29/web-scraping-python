"""Genera los datasets de respaldo de la práctica (carpeta datos/).

Uso:  python scraper.py
"""
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

DATOS = Path(__file__).parent / "datos"
CABECERAS = {"User-Agent": "Mozilla/5.0 (practica de clase - web scraping)"}

MARCAS = ["hacendado", "deliplus", "bosque verde"]
FORMATOS = ["paquete", "caja", "botella", "pack", "bote", "bandeja", "pieza",
            "tarro", "lata", "tarrina", "brick", "garrafa", "malla", "sobre"]


# ---------- Mercadona: solo sitemap.xml (permitido en su robots.txt) ----------

def scrapear_mercadona():
    r = requests.get("https://tienda.mercadona.es/sitemap.xml", headers=CABECERAS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    urls = [loc.text for loc in soup.find_all("loc") if "/product/" in loc.text]

    filas = []
    for url in urls:
        _, id_producto, slug = url.rsplit("/", 2)
        nombre = slug.replace("-", " ")
        filas.append({
            "id": id_producto,
            "nombre": nombre,
            "marca": next((m for m in MARCAS if m in nombre), "otra"),
            "formato": next((f for f in FORMATOS if re.search(rf"\b{f}\b", nombre)), "otro"),
            "url": url,
        })
    return pd.DataFrame(filas)


# ---------- books.toscrape.com: web hecha para practicar ----------

BASE_LIBROS = "https://books.toscrape.com/"
ESTRELLAS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


def descargar(url):
    r = requests.get(url, headers=CABECERAS, timeout=30)
    r.raise_for_status()
    r.encoding = "utf-8"
    return BeautifulSoup(r.text, "html.parser")


def leer_libro(tarjeta, categoria):
    return {
        "titulo": tarjeta.h3.a["title"],
        "categoria": categoria,
        "precio": float(tarjeta.select_one(".price_color").text.replace("£", "")),
        "estrellas": ESTRELLAS[tarjeta.select_one(".star-rating")["class"][1]],
        "en_stock": "In stock" in tarjeta.select_one(".availability").text,
    }


def scrapear_libros(pausa=0.2):
    portada = descargar(BASE_LIBROS)
    categorias = {a.text.strip(): urljoin(BASE_LIBROS, a["href"])
                  for a in portada.select(".side_categories ul li ul li a")}

    libros = []
    for categoria, url in categorias.items():
        while url:
            pagina = descargar(url)
            libros += [leer_libro(t, categoria) for t in pagina.select("article.product_pod")]
            siguiente = pagina.select_one("li.next a")
            url = urljoin(url, siguiente["href"]) if siguiente else None
            time.sleep(pausa)
        print(f"{categoria}: ok")
    return pd.DataFrame(libros)


if __name__ == "__main__":
    DATOS.mkdir(exist_ok=True)
    mercadona = scrapear_mercadona()
    mercadona.to_csv(DATOS / "mercadona_productos.csv", index=False)
    print("Mercadona:", len(mercadona), "productos")

    libros = scrapear_libros()
    libros.to_csv(DATOS / "libros.csv", index=False)
    print("Libros:", len(libros))
