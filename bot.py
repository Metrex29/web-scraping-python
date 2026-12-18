from playwright.sync_api import sync_playwright

frases = []
with sync_playwright() as p:
    navegador = p.chromium.launch(channel="chrome", slow_mo=300)  # o channel="msedge"
    pagina = navegador.new_page()
    pagina.goto("https://quotes.toscrape.com/js/")

    while True:
        pagina.wait_for_selector(".quote")  # esperar a que se pinten
        for q in pagina.locator(".quote").all():
            frases.append(q.locator(".text").inner_text())

        siguiente = pagina.locator("li.next a")
        if siguiente.count() == 0:
            break
        siguiente.click()

    navegador.close()

print(len(frases), "frases")
