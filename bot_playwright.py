"""Bot que abre Chrome y va pasando de página en página recogiendo frases.

Uso:  python bot_playwright.py           (se ve el navegador)
      python bot_playwright.py --oculto  (sin ventana)
"""
import sys
from pathlib import Path

import pandas as pd
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")  # para que las tildes salgan bien en Jupyter

URL = "https://quotes.toscrape.com/js/"
OCULTO = "--oculto" in sys.argv

frases = []
with sync_playwright() as p:
    # Usamos el Chrome o el Edge del ordenador; si no hay, el Chromium de Playwright
    for canal in ["chrome", "msedge", None]:
        try:
            navegador = p.chromium.launch(channel=canal, headless=OCULTO, slow_mo=0 if OCULTO else 300)
            break
        except Exception:
            if canal is None:
                raise
    pagina = navegador.new_page()
    pagina.goto(URL)

    numero = 1
    while True:
        pagina.wait_for_selector(".quote")  # esperamos a que el JavaScript pinte las frases
        for q in pagina.locator(".quote").all():
            frases.append({
                "frase": q.locator(".text").inner_text().strip("“”"),
                "autor": q.locator(".author").inner_text(),
                "etiquetas": ",".join(q.locator(".tag").all_inner_texts()),
                "pagina": numero,
            })
        print(f"Página {numero}: {len(frases)} frases")

        siguiente = pagina.locator("li.next a")
        if siguiente.count() == 0:
            break
        siguiente.click()  # el bot pulsa "Next" como una persona
        numero += 1

    navegador.close()

Path("datos").mkdir(exist_ok=True)
pd.DataFrame(frases).to_csv("datos/frases.csv", index=False)
print("Total:", len(frases), "frases -> datos/frases.csv")
