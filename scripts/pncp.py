"""Contratos da prefeitura publicados no PNCP (Portal Nacional de Contratações Públicas, Lei 14.133/2021).

O PNCP é federal e responde de qualquer lugar: traz o que a API da prefeitura não tem (nome da empresa,
data de assinatura e vigência de cada contrato, número do processo e link para o documento).

Uso:  python3 scripts/pncp.py --anos 2025 2026 [--cnpj 87613477000120]
Grava ingest/cache/pncp/contratos-AAAA.json (por ano de assinatura). Sem o CNPJ, lê o da prefeitura em ingest/config.ts.
Pessoa física contratada: CPF mascarado e nome omitido, como no resto do site.
"""
import argparse, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date, timedelta
from pathlib import Path

BASE = 'https://pncp.gov.br/api/consulta/v1/contratos'
SAIDA = Path('ingest/cache/pncp')
FONTE = 'Portal Nacional de Contratações Públicas (PNCP), contratos publicados pela prefeitura'
UA = {'User-Agent': 'olho-vivo (projeto civico; github.com/gabrielseibel)', 'Accept': 'application/json'}


def cnpj_config():
    m = re.search(r"MUNICIPIO_CNPJ['\"]?\s*,\s*['\"](\d{14})", Path('ingest/config.ts').read_text())
    return m.group(1) if m else None


def pegar(params, tentativas=4):
    url = BASE + '?' + urllib.parse.urlencode(params)
    for t in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                if r.status == 204:
                    return {'data': [], 'totalPaginas': 0}
                corpo = r.read()
                return json.loads(corpo) if corpo.strip() else {'data': [], 'totalPaginas': 0}
        except urllib.error.HTTPError as e:
            if e.code == 204:
                return {'data': [], 'totalPaginas': 0}
            if e.code in (400, 422):
                raise
            print(f'  PNCP {e.code}, tentando de novo', file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f'  PNCP {type(e).__name__}: {e}', file=sys.stderr)
        time.sleep(5 * (t + 1))
    raise RuntimeError(f'PNCP não respondeu: {url}')


def mascarar(doc):
    d = re.sub(r'\D', '', doc or '')
    return f'***.{d[3:6]}.{d[6:9]}-**' if len(d) == 11 else d


def enxuto(c):
    pf = (c.get('tipoPessoa') or '').upper() == 'PF' or len(re.sub(r'\D', '', c.get('niFornecedor') or '')) == 11
    nome = lambda x: (x or {}).get('nome') if isinstance(x, dict) else x
    return {
        'controle': c.get('numeroControlePNCP'),
        'ano': c.get('anoContrato'),
        'sequencial': c.get('sequencialContrato'),
        'numero': c.get('numeroContratoEmpenho'),
        'processo': c.get('processo'),
        'tipo': nome(c.get('tipoContrato')),
        'categoria': nome(c.get('categoriaProcesso')),
        'objeto': c.get('objetoContrato'),
        'complemento': c.get('informacaoComplementar'),
        'fornecedor': mascarar(c.get('niFornecedor')),
        'pf': pf,
        'nomeFornecedor': None if pf else c.get('nomeRazaoSocialFornecedor'),
        'valorInicial': c.get('valorInicial'),
        'valorGlobal': c.get('valorGlobal'),
        'valorParcela': c.get('valorParcela'),
        'parcelas': c.get('numeroParcelas'),
        'assinatura': c.get('dataAssinatura'),
        'vigenciaInicio': c.get('dataVigenciaInicio'),
        'vigenciaFim': c.get('dataVigenciaFim'),
        'publicacao': (c.get('dataPublicacaoPncp') or '')[:10] or None,
        'unidade': (c.get('unidadeOrgao') or {}).get('nomeUnidade'),
        'compra': c.get('numeroControlePncpCompra'),
        'receita': c.get('receita'),
    }


def janelas(ano):
    ini = date(ano, 1, 1)
    fim = min(date(ano, 12, 31), date.today())
    while ini <= fim:
        prox = min(date(ini.year + (ini.month + 2) // 12, (ini.month + 2) % 12 + 1, 1) - timedelta(days=1), fim)
        yield ini, prox
        ini = prox + timedelta(days=1)


def coletar(cnpj, ano):
    vistos = {}
    for ini, fim in janelas(ano):
        pagina, total = 1, 1
        while pagina <= total:
            j = pegar({'dataInicial': ini.strftime('%Y%m%d'), 'dataFinal': fim.strftime('%Y%m%d'), 'cnpjOrgao': cnpj,
                       'pagina': pagina, 'tamanhoPagina': 500})
            total = j.get('totalPaginas') or 0
            for c in j.get('data') or []:
                e = enxuto(c)
                vistos[e['controle'] or f"{e['ano']}-{e['sequencial']}"] = e
            pagina += 1
            time.sleep(0.5)
        print(f'  {ini:%d/%m}–{fim:%d/%m/%Y}: {len(vistos)} contratos até aqui')
    return sorted(vistos.values(), key=lambda e: (e['assinatura'] or '', e['sequencial'] or 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--anos', nargs='+', type=int, default=[date.today().year])
    ap.add_argument('--cnpj', default=None)
    a = ap.parse_args()
    cnpj = re.sub(r'\D', '', a.cnpj or cnpj_config() or '')
    if len(cnpj) != 14:
        sys.exit('CNPJ da prefeitura não encontrado (use --cnpj)')
    SAIDA.mkdir(parents=True, exist_ok=True)
    for ano in a.anos:
        print(f'PNCP: contratos de {ano} do órgão {cnpj} (publicados no ano)')
        try:
            lista = coletar(cnpj, ano)
        except Exception as e:  # noqa: BLE001
            print(f'  ✖ {ano}: {e}; fica o arquivo anterior', file=sys.stderr)
            continue
        if not lista and (SAIDA / f'contratos-{ano}.json').exists():
            print(f'  {ano}: nada novo; fica o arquivo anterior')
            continue
        total = sum(c['valorGlobal'] or 0 for c in lista)
        (SAIDA / f'contratos-{ano}.json').write_text(json.dumps(
            {'fonte': FONTE, 'orgao': cnpj, 'ano': ano, 'baixadoEm': date.today().isoformat(), 'contratos': lista},
            ensure_ascii=False, indent=0))
        print(f'✔ {ano}: {len(lista)} contratos, R$ {total:,.2f} (valor global), '
              f'{sum(1 for c in lista if c["nomeFornecedor"])} com nome da empresa')


if __name__ == '__main__':
    main()
