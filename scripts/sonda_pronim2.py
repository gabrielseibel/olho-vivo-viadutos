"""Sonda 2: testa o geraxml.asp direto (sem navegador) com variações de TipoDespesa e período."""
import io, re, sys, time, urllib.request, zipfile, http.cookiejar
import xml.etree.ElementTree as ET
from collections import Counter
B = 'https://webapp1-viadutos.cidade360.cloud/pronimtb'
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
op.addheaders = [('User-Agent', 'olho-vivo (projeto civico; github.com/gabrielseibel)')]
def get(u, t=300):
    with op.open(u, timeout=t) as r: return r.read()
get(f'{B}/index.asp?acao=10&item=6')
def tenta(rot, q, zipnome='empenhos.zip'):
    t0 = time.time()
    try:
        r = get(f'{B}/geraxml.asp?{q}')
        z = get(f'{B}/dll/{zipnome}')
        zf = zipfile.ZipFile(io.BytesIO(z)); nome = zf.namelist()[0]; x = zf.read(nome)
        root = ET.fromstring(x)
        cats = Counter((p.findtext('CategoriaEconomica/Descricao') or '')[:30] for p in root)
        tot = sum(float((p.findtext('ValorEmpenhado') or '0').replace('R$', '').replace('.', '').replace(',', '.').strip() or 0) for p in root)
        print(f'{rot}: resp {len(r)}B {r[:120]!r} | zip {len(z)}B {nome} | {len(root)} registros, R$ {tot:,.2f} | {time.time()-t0:.0f}s | {cats.most_common(5)}')
    except Exception as e:
        print(f'{rot}: ERRO {type(e).__name__} {e}')
base = 'item=6&banco=DW_LC131_FC_13&exercicio=2026&dataInicial=20261101&dataFinal=20261130&unidadeGestora=-1&nmFornecedor=&TipoEsportacaoDados=2'
for td in ['0', '-1', '', '1', '2', '3']:
    tenta(f'TipoDespesa={td!r}', f'{base}&TipoDespesa={td}')
tenta('sem TipoDespesa', base)
tenta('TipoEsportacaoDados=1 (csv?)', base.replace('TipoEsportacaoDados=2', 'TipoEsportacaoDados=1') + '&TipoDespesa=0')
# itens de outras exportações (item=5 = ?), mostra o nome do zip na resposta
for it in ['1', '2', '3', '4', '5', '7']:
    try:
        r = get(f'{B}/geraxml.asp?item={it}&banco=DW_LC131_FC_13&exercicio=2026&dataInicial=20261101&dataFinal=20261130&unidadeGestora=-1&nmFornecedor=&TipoDespesa=0&TipoEsportacaoDados=2')
        print(f'item={it}: {len(r)}B {r[:300]!r}')
    except Exception as e: print(f'item={it}: ERRO {e}')
