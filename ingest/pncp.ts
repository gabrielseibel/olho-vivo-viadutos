// Contratos da prefeitura publicados no PNCP (scripts/pncp.py → ingest/cache/pncp/contratos-AAAA.json).
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { limparDescricao } from './normalize';

export const DIR_PNCP = 'ingest/cache/pncp';

export interface ContratoPncpRaw {
  controle: string | null;
  ano: number;
  sequencial: number;
  numero: string | null;
  processo: string | null;
  tipo: string | null;
  objeto: string | null;
  fornecedor: string;          // CNPJ só com dígitos (CPF já mascarado)
  pf: boolean;
  nomeFornecedor: string | null;
  valorGlobal: number | null;
  valorInicial: number | null;
  assinatura: string | null;
  vigenciaInicio: string | null;
  vigenciaFim: string | null;
  receita?: boolean | null;
}

export interface ContratoPncp {
  numero: string;
  objeto: string;
  assinatura: string | null;
  fim: string | null;
  valor: number;
  link: string;
}

let cache: { orgao: string; lista: ContratoPncpRaw[] } | null = null;

export function lerContratosPncp(dir = DIR_PNCP): { orgao: string; lista: ContratoPncpRaw[] } {
  if (cache) return cache;
  const lista: ContratoPncpRaw[] = [];
  let orgao = '';
  if (existsSync(dir)) {
    for (const f of readdirSync(dir).filter((x) => /^contratos-\d{4}\.json$/.test(x)).sort()) {
      try {
        const j = JSON.parse(readFileSync(`${dir}/${f}`, 'utf8')) as { orgao: string; contratos: ContratoPncpRaw[] };
        orgao = j.orgao || orgao;
        lista.push(...(j.contratos ?? []));
      } catch { /* arquivo com problema: segue sem ele */ }
    }
  }
  cache = { orgao, lista };
  return cache;
}

/** Nome da empresa segundo o PNCP (para quando o cadastro de CNPJ não respondeu). */
export function nomesPncp(): Map<string, string> {
  const m = new Map<string, string>();
  for (const c of lerContratosPncp().lista) if (!c.pf && c.nomeFornecedor && /^\d{14}$/.test(c.fornecedor)) m.set(c.fornecedor, c.nomeFornecedor);
  return m;
}

/** Contratos de uma empresa que valiam no ano (assinados até o fim do ano e ainda vigentes no começo dele). */
export function contratosDoAno(ano: number): Map<string, ContratoPncp[]> {
  const { orgao, lista } = lerContratosPncp();
  const ini = `${ano}-01-01`, fim = `${ano}-12-31`;
  const m = new Map<string, ContratoPncp[]>();
  for (const c of lista) {
    if (c.pf || c.receita || !/^\d{14}$/.test(c.fornecedor)) continue;
    const assinado = c.assinatura ?? c.vigenciaInicio;
    if (assinado && assinado > fim) continue;
    if (!(assinado?.startsWith(String(ano)) || (c.vigenciaFim && c.vigenciaFim >= ini))) continue;
    const objeto = limparDescricao(c.objeto ?? '').slice(0, 220);
    const x: ContratoPncp = {
      numero: c.numero || `${c.sequencial}/${c.ano}`,
      objeto,
      assinatura: assinado,
      fim: c.vigenciaFim,
      valor: Math.round((c.valorGlobal ?? c.valorInicial ?? 0) * 100) / 100,
      link: `https://pncp.gov.br/app/contratos/${orgao}/${c.ano}/${c.sequencial}`,
    };
    m.set(c.fornecedor, [...(m.get(c.fornecedor) ?? []), x]);
  }
  for (const l of m.values()) l.sort((a, b) => (b.assinatura ?? '').localeCompare(a.assinatura ?? ''));
  return m;
}
