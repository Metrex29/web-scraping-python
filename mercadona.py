import warnings

import pandas as pd
import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

# el sitemap es XML; html.parser nos vale y evita instalar lxml
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

CABECERAS = {"User-Agent": "Mozilla/5.0 (practica de web scraping)"}
MARCAS = ["hacendado", "deliplus", "bosque verde"]

r = requests.get("https://tienda.mercadona.es/sitemap.xml", headers=CABECERAS, timeout=30)
r.raise_for_status()
soup = BeautifulSoup(r.text, "html.parser")

filas = []
for loc in soup.find_all("loc"):
    url = loc.text
    if "/product/" in url:
        nombre = url.rsplit("/", 1)[1].replace("-", " ")
        marca = next((m for m in MARCAS if m in nombre), "otra")
        filas.append({"nombre": nombre, "marca": marca, "url": url})

df = pd.DataFrame(filas)
df.to_csv("mercadona.csv", index=False)
print(len(df), "productos")
print(df["marca"].value_counts())
print("Con chocolate:", df["nombre"].str.contains("chocolate").sum())
