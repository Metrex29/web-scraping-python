import time
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

CABECERAS = {"User-Agent": "Mozilla/5.0 (practica de web scraping)"}
ESTRELLAS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}

url = "https://books.toscrape.com/catalogue/category/books/mystery_3/index.html"
libros = []

while url:
    r = requests.get(url, headers=CABECERAS, timeout=30)
    r.raise_for_status()
    r.encoding = "utf-8"
    pagina = BeautifulSoup(r.text, "html.parser")

    for t in pagina.select("article.product_pod"):
        libros.append({
            "titulo": t.h3.a["title"],
            "precio": float(t.select_one(".price_color").text.replace("£", "")),
            "estrellas": ESTRELLAS[t.select_one(".star-rating")["class"][1]],
            "en_stock": "In stock" in t.select_one(".availability").text,
        })

    siguiente = pagina.select_one("li.next a")
    url = urljoin(url, siguiente["href"]) if siguiente else None
    time.sleep(0.5)  # una pausa para no cargar el servidor

df = pd.DataFrame(libros)
df.to_csv("libros.csv", index=False)
print(len(df), "libros")
print(df.sort_values(["estrellas", "precio"], ascending=[False, True]).head())
