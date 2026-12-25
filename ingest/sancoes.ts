// Empresas em cadastros federais de punidas (CEIS e CNEP, da CGU), cruzadas com os CNPJs do site por
// scripts/sancoes_cgu.py e gravadas em ingest/cache/sancoes/sancoes.json.
import { existsSync, readFileSync } from 'node:fs';

export const ARQ_SANCOES = 'ingest/cache/sancoes/sancoes.json';

export interface Sancao {
  cadastro: 'CEIS' | 'CNEP';
  nome: string;
  categoria: string;
  inicio: string | null;
  fim: string | null;
  orgao: string;
  uf: string;
  esfera: string;
  processo: string;
  fundamentacao: string;
  abrangencia: string;
}

export function lerSancoes(arquivo = ARQ_SANCOES): Map<string, Sancao[]> {
  if (!existsSync(arquivo)) return new Map();
  try {
    const j = JSON.parse(readFileSync(arquivo, 'utf8')) as { empresas?: Record<string, Sancao[]> };
    return new Map(Object.entries(j.empresas ?? {}));
  } catch {
    return new Map();
  }
}
