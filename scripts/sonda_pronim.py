"""Sonda: gera a exportação de empenhos do Pronim TB num navegador sem tela e guarda o que voltou."""
import sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

B = 'https://webapp1-viadutos.cidade360.cloud/pronimtb'
OUT = Path('sonda'); OUT.mkdir(exist_ok=True)

with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(accept_downloads=True, locale='pt-BR')
    pg = ctx.new_page()
    reqs = []
    pg.on('request', lambda r: reqs.append(f'{r.method} {r.url} {(r.post_data or "")[:1500]}') if 'cidade360' in r.url and not r.url.endswith(('.js', '.gif', '.png', '.css', '.jpg')) else None)
    pg.goto(f'{B}/index.asp?acao=10&item=6', wait_until='networkidle', timeout=90000)
    pg.select_option('#cmbAno', '2026'); time.sleep(2)
    pg.fill('#txtDataInicial', '01/11/2026'); pg.fill('#txtDataFinal', '30/11/2026')
    try:
        with pg.expect_download(timeout=120000) as d:
            pg.click('input[value="Gerar"]')
        dl = d.value
        dl.save_as(OUT / f'download-{dl.suggested_filename}')
        print('download:', dl.suggested_filename)
    except Exception as e:
        print('sem download:', type(e).__name__, e)
        time.sleep(10)
    (OUT / 'resultado-empenhos.html').write_text(pg.content())
    print('url final:', pg.url)
    (OUT / 'requisicoes.txt').write_text('\n'.join(reqs))
    br.close()
