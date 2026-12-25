"""Gastos da prefeitura no portal de transparência Pronim TB (Cidade360/GovBR).

O portal tem uma exportação pública de empenhos ("Despesas > Exportar Dados > Empenhos") que gera um XML
compactado: geraxml.asp?item=6&... e depois dll/empenhos.zip. Cada empenho traz data, credor, CPF/CNPJ,
secretaria, elemento de despesa, licitação, contrato, valores empenhado/liquidado/pago/anulado, os itens
comprados (quantidade e preço) e as notas fiscais.

Uso:
  python3 scripts/pronim.py --anos 2025 2026          # baixa (mês a mês) e converte
  python3 scripts/pronim.py --anos 2026 --so-converter # só refaz os arquivos do site a partir do que já baixou

Grava:
  ingest/cache/pronim/empenhos-AAAA.json   registros enxutos (CPF reduzido aos 6 dígitos do meio, sem nome de pessoa física)
  ingest/cache/sys523/empenhos-AAAA.json   no formato que o resto do site já entende
  ingest/cache/sys523/licitacoes-AAAA.json licitações usadas nos empenhos do ano, com os itens comprados
  ingest/cache/pronim/tce-AAAA.csv         datas, secretarias, elemento e pagamentos (colunas do leitor do TCE)
  ingest/cache/pronim/diarias-AAAA.json    diárias (cargo, destino, motivo; sem nome)
"""
import argparse, csv, io, json, re, sys, time, unicodedata, urllib.request, zipfile, http.cookiejar
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date
from pathlib import Path

PORTAL = 'https://webapp1-viadutos.cidade360.cloud/pronimtb'
UA = 'olho-vivo (projeto civico; github.com/gabrielseibel)'
DIR = Path('ingest/cache/pronim')
DIR_SYS = Path('ingest/cache/sys523')


def cnpj_municipio():
    m = re.search(r"MUNICIPIO_CNPJ['\"]?\s*,\s*['\"](\d{14})", Path('ingest/config.ts').read_text())
    return m.group(1) if m else ''


def num(s):
    s = (s or '').replace('R$', '').strip()
    if not s:
        return 0.0
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return 0.0


def iso(s):
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', (s or '').strip())
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else None


def reduzir_cpf(doc):
    """CPF: só os 6 dígitos do meio (os mesmos que o site mostra), num número de 11 dígitos."""
    d = re.sub(r'\D', '', doc or '')
    return f'000{d[3:9]}00' if len(d) == 11 else d


def txt(el, caminho):
    v = el.findtext(caminho)
    return v.strip() if v and v.strip() else None


class Portal:
    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.op.addheaders = [('User-Agent', UA)]
        self.banco = {}

    def get(self, caminho, tempo=300):
        with self.op.open(f'{PORTAL}/{caminho}', timeout=tempo) as r:
            return r.read()

    def nome_banco(self, ano):
        """O portal guarda cada ano numa base com nome próprio (opção "2026|DW_LC131_FC_13|" no seletor de ano)."""
        if not self.banco:
            pagina = self.get('index.asp?acao=10&item=6').decode('latin-1')
            self.banco = {int(a): b for a, b in re.findall(r'value="(\d{4})\|(DW_[A-Z0-9_]+)\|"', pagina)}
        return self.banco.get(ano)

    def empenhos(self, ano, ini, fim, tentativas=4):
        banco = self.nome_banco(ano)
        if not banco:
            raise RuntimeError(f'base do ano {ano} não encontrada no portal')
        q = (f'geraxml.asp?item=6&banco={banco}&exercicio={ano}&dataInicial={ini:%Y%m%d}&dataFinal={fim:%Y%m%d}'
             f'&unidadeGestora=-1&nmFornecedor=&TipoDespesa=&TipoEsportacaoDados=2')
        for t in range(tentativas):
            try:
                self.get(q)
                z = zipfile.ZipFile(io.BytesIO(self.get('dll/empenhos.zip')))
                raiz = ET.fromstring(z.read(z.namelist()[0]))
                regs = list(raiz)
                # o arquivo tem nome fixo no servidor: confere se é mesmo o pedido (ano e período)
                datas = [iso(r.findtext('DataEmissaoEmpenho')) for r in regs]
                fora = [d for d in datas if d and not (f'{ini:%Y-%m-%d}' <= d <= f'{fim:%Y-%m-%d}')]
                if regs and (fora or any(txt(r, 'Exercicio') != str(ano) for r in regs)):
                    raise RuntimeError(f'arquivo de outro pedido ({len(fora)} datas fora do período)')
                return regs
            except Exception as e:  # noqa: BLE001
                print(f'    {ini:%m/%Y}: {type(e).__name__}: {e}; tentando de novo', file=sys.stderr)
                time.sleep(10 * (t + 1))
        raise RuntimeError(f'portal não entregou {ini:%m/%Y}')


def enxuto(r, municipio):
    doc = re.sub(r'\D', '', r.findtext('CPFCNPJ') or '')
    pf = len(doc) == 11
    desd = txt(r, 'DesdobramentoDespesa/Identificacao') or txt(r, 'CategoriaEconomica/Identificacao') or ''
    pessoal = re.sub(r'\D', '', desd).startswith('31')
    itens = []
    for i in r.findall('Itens/Item'):
        itens.append({
            'descricao': txt(i, 'Item'),
            'quantidade': num(i.findtext('Quantidade')),
            'valorUnitario': num(i.findtext('ValorUnitario')),
            'valorTotal': num(i.findtext('ValorTotal')),
        })
    notas = []
    for d in r.findall('documentosComprobatorios/DocumentosComprobatorios'):
        notas.append({
            'data': iso(d.findtext('dt_emissao_documento')) or iso(d.findtext('dt_liquidacao')),
            'liquidacao': iso(d.findtext('dt_liquidacao')),
            'tipo': txt(d, 'desc_tipo_documento'),
            'numero': txt(d, 'num_documento'),
            'valor': num(d.findtext('valor_documento')),
        })
    viagem = r.find('informacoesviagem/InformacoesViagem')
    cargos = []
    for b in r.findall('ListaBeneficiarios/ListaBeneficiarios'):
        for parte in (b.findtext('Beneficiarios') or '').split('/'):
            p = parte.strip().split('*')
            if len(p) >= 2 and p[1].strip():
                cargos.append(p[1].strip().lstrip('A').strip() if p[1].strip().startswith('Aoficial') else p[1].strip())
    return {
        'numero': int(re.sub(r'\D', '', r.findtext('NumeroEmpenho') or '0') or 0),
        'data': iso(r.findtext('DataEmissaoEmpenho')),
        'categoriaEmpenho': txt(r, 'CategoriaEmpenho'),
        # folha (elemento 3.1) com credor pessoa física: lançada como folha da prefeitura, sem nome de servidor
        'credor': None if pf else txt(r, 'Credor'),
        'documento': municipio if (pf and pessoal and municipio) else reduzir_cpf(doc),
        'pf': pf and not pessoal,
        'orgao': txt(r, 'Orgao'),
        'unidade': txt(r, 'Unidade'),
        'funcao': txt(r, 'Funcao'),
        'programa': txt(r, 'Programa'),
        'acao': txt(r, 'Acao/Descricao'),
        'fonte': txt(r, 'FonteRecurso/Descricao'),
        'elemento': desd,
        'elementoNome': txt(r, 'DesdobramentoDespesa/Descricao') or txt(r, 'CategoriaEconomica/Descricao'),
        'modalidade': txt(r, 'ModalidadeLicitacao'),
        'numeroLicitacao': int(re.sub(r'\D', '', r.findtext('NumeroLicitacao') or '') or 0) or None,
        'anoLicitacao': int(re.sub(r'\D', '', r.findtext('AnoLicitacao') or '') or 0) or None,
        'homologacao': iso(r.findtext('DataHomologacao')),
        'processo': txt(r, 'ProcessoCompra'),
        'contrato': txt(r, 'NumeroContrato'),
        'convenio': txt(r, 'NumeroConvenio'),
        'empenhado': num(r.findtext('ValorEmpenhado')),
        'liquidado': num(r.findtext('ValorLiquidado')),
        'pago': num(r.findtext('ValorPago')),
        'anulado': num(r.findtext('ValorAnulado')),
        'itens': itens,
        'notas': notas,
        'viagem': None if viagem is None else {
            'inicio': iso(viagem.findtext('Data_Inicial_Viagem')), 'fim': iso(viagem.findtext('Data_final_Viagem')),
            'destino': txt(viagem, 'Destino_Viagem'), 'objetivo': txt(viagem, 'Objetivo_Viagem'),
            'quantidade': num(viagem.findtext('Quantidade')), 'cargos': cargos,
        },
    }


def baixar(ano):
    p = Portal()
    hoje = date.today()
    regs = {}
    for mes in range(1, 13):
        ini = date(ano, mes, 1)
        if ini > hoje:
            break
        fim = date(ano + (mes == 12), mes % 12 + 1, 1)
        fim = date.fromordinal(fim.toordinal() - 1)
        lista = p.empenhos(ano, ini, min(fim, hoje))
        for r in lista:
            e = enxuto(r, MUNICIPIO)
            regs[e['numero']] = e
        print(f'  {mes:02d}/{ano}: {len(lista)} empenhos (total {len(regs)})')
        time.sleep(3)
    return sorted(regs.values(), key=lambda e: e['numero'])


def descricao(e):
    """O portal não traz o histórico do empenho: usa os itens (o que foi comprado) ou o elemento."""
    itens = [i['descricao'] for i in e['itens'] if i['descricao']]
    if itens:
        t = itens[0] if len(itens) == 1 else f'{itens[0]} e mais {len(itens) - 1} {"item" if len(itens) == 2 else "itens"}'
    else:
        t = (e['elementoNome'] or 'Despesa').capitalize()
    if e['viagem'] and e['viagem'].get('objetivo'):
        t = f"{t} ({e['viagem']['objetivo']}{', ' + e['viagem']['destino'] if e['viagem'].get('destino') else ''})"
    return t


def converter(ano):
    regs = json.loads((DIR / f'empenhos-{ano}.json').read_text())['empenhos']
    DIR_SYS.mkdir(parents=True, exist_ok=True)
    for e in regs:
        # "Folha de Pagamento Servidores" vem com CNPJ fictício (00000000000002): é a folha da prefeitura
        if len(e['documento']) == 14 and int(e['documento']) < 1000 and MUNICIPIO:
            e['documento'] = MUNICIPIO
    # A Câmara de Vereadores aparece como órgão na mesma exportação: fica como entidade 2 (fora dos gastos da prefeitura)
    ent = lambda e: 2 if re.search(r'c[aâ]mara (de vereadores|municipal)', e['orgao'] or '', re.I) else 1
    sys_emp = [{
        'entidade': ent(e), 'ano': ano, 'numeroEmpenho': e['numero'], 'valor': round(e['empenhado'] - e['anulado'], 2),
        'cpfCnpj': e['documento'], 'fonteRecurso': e['fonte'] or '', 'descricao': descricao(e),
    } for e in regs]
    (DIR_SYS / f'empenhos-{ano}.json').write_text(json.dumps(sys_emp, ensure_ascii=False))

    # licitações citadas nos empenhos, com os itens efetivamente comprados (para comparar preços)
    lics = {}
    for e in regs:
        if not e['numeroLicitacao'] or not e['modalidade'] or re.search(r'n[aã]o se aplica', e['modalidade'], re.I):
            continue
        a = e['anoLicitacao'] or ano
        k = (a, e['numeroLicitacao'], e['modalidade'])
        l = lics.setdefault(k, {
            'entidade': 1, 'ano': a, 'numeroLicitacao': a * 100000 + e['numeroLicitacao'], 'numeroModalidade': e['numeroLicitacao'],
            'modalidade': e['modalidade'], 'homologacao': e['homologacao'], 'abertura': None, 'situacao': 'Homologada',
            'valorEstimado': 0.0, 'valorHomologado': 0.0, 'objetivo': None, 'listaItensxLicitacoes': [],
        })
        l['valorHomologado'] = round(l['valorHomologado'] + e['empenhado'] - e['anulado'], 2)
        for i in e['itens']:
            if not i['descricao'] or not i['quantidade']:
                continue
            l['listaItensxLicitacoes'].append({
                'codigo': len(l['listaItensxLicitacoes']) + 1, 'descricao': i['descricao'], 'quantidade': i['quantidade'],
                'unidade': None, 'valorUnitarioEstimado': i['valorUnitario'], 'valorTotalEstimado': i['valorTotal'],
            })
        if not l['objetivo']:
            l['objetivo'] = descricao(e)
    (DIR_SYS / f'licitacoes-{ano}.json').write_text(json.dumps(list(lics.values()), ensure_ascii=False))

    # datas, secretarias, elemento e pagamentos, nas colunas que o leitor do TCE já conhece
    with open(DIR / f'tce-{ano}.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(['ANO_EMPENHO', 'NR_EMPENHO', 'DT_EMPENHO', 'NM_CREDOR', 'CPF_CNPJ', 'DS_UNIDADE_ORCAMENTARIA', 'CD_ELEMENTO',
                    'VL_EMPENHO', 'VL_LIQUIDADO', 'VL_PAGO', 'DT_PAGAMENTO', 'DS_MODALIDADE', 'NR_LICITACAO'])
        for e in regs:
            ult = max((n['liquidacao'] or '' for n in e['notas']), default='') if e['pago'] else ''
            w.writerow([ano, e['numero'], e['data'] or '', e['credor'] or '', e['documento'], e['orgao'] or '', e['elemento'],
                        f"{e['empenhado'] - e['anulado']:.2f}", f"{e['liquidado']:.2f}", f"{e['pago']:.2f}", ult,
                        e['modalidade'] or '',
                        ((e['anoLicitacao'] or ano) * 100000 + e['numeroLicitacao']) if e['numeroLicitacao'] and e['modalidade'] and not re.search(r'n[aã]o se aplica', e['modalidade'], re.I) else ''])

    diarias = [{
        'dataSaida': e['viagem']['inicio'] or e['data'], 'dataRetorno': e['viagem']['fim'], 'servidor': None,
        'cargo': (e['viagem']['cargos'] or ['Não informado'])[0], 'secretaria': e['orgao'] or '', 'destino': e['viagem']['destino'] or '',
        'motivo': e['viagem']['objetivo'] or '', 'quantidade': e['viagem']['quantidade'] or 1, 'valorUnitario': None,
        'valorTotal': round(e['empenhado'] - e['anulado'], 2), 'numeroEmpenho': e['numero'],
    } for e in regs if e['viagem'] and re.sub(r'\D', '', e['elemento']).startswith('339014')]
    (DIR / f'diarias-{ano}.json').write_text(json.dumps(diarias, ensure_ascii=False))
    total = sum(e['empenhado'] - e['anulado'] for e in regs)
    print(f'✔ {ano}: {len(regs)} empenhos (R$ {total:,.2f}), {len(lics)} licitações, {len(diarias)} diárias')


MUNICIPIO = ''

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--anos', nargs='+', type=int, default=[date.today().year])
    ap.add_argument('--so-converter', action='store_true')
    a = ap.parse_args()
    MUNICIPIO = cnpj_municipio()
    DIR.mkdir(parents=True, exist_ok=True)
    for ano in a.anos:
        if not a.so_converter:
            print(f'Pronim: empenhos de {ano}')
            try:
                regs = baixar(ano)
            except Exception as e:  # noqa: BLE001
                print(f'  ✖ {ano}: {e}; fica o que já foi baixado', file=sys.stderr)
                if not (DIR / f'empenhos-{ano}.json').exists():
                    continue
            else:
                (DIR / f'empenhos-{ano}.json').write_text(json.dumps(
                    {'fonte': f'Portal da Transparência da prefeitura ({PORTAL})', 'ano': ano,
                     'baixadoEm': date.today().isoformat(), 'empenhos': regs}, ensure_ascii=False))
        converter(ano)
