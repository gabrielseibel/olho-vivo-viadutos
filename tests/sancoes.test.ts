import { test } from 'node:test';
import assert from 'node:assert/strict';
import { detectarAlertas } from '../ingest/rules';
import type { Empenho, Fornecedor } from '../ingest/types';
import type { Sancao } from '../ingest/sancoes';

const emp = (n: number, data: string, valor: number) => ({
  key: `2026-${n}`, ano: 2026, numero: n, dataEmpenho: data, dataAproximada: false, dataLicitacao: null, tipoCredor: 'PJ',
  cpfCnpj: '12345678000199', valorEmpenhado: valor, semLicitacao: false, categoria: 'outros', licitacaoKey: null, modalidade: null, descricao: 'Serviço',
}) as unknown as Empenho;
const forn = [{ cpfCnpj: '12345678000199', tipo: 'PJ', nome: 'Exemplo Serviços Ltda' }] as unknown as Fornecedor[];
const sancao = (o: Partial<Sancao>): Sancao => ({
  cadastro: 'CEIS', nome: 'EXEMPLO', categoria: 'Impedimento/proibição de contratar com prazo determinado', inicio: '2026-03-01', fim: '2027-03-01',
  orgao: 'Prefeitura de Outra Cidade', uf: 'RS', esfera: 'MUNICIPAL', processo: '1', fundamentacao: '', abrangencia: 'Todas as esferas em todo o território nacional', ...o,
});
const rodar = (s: Sancao[]) => detectarAlertas({ ano: 2026, empenhos: [emp(1, '2026-02-10', 1000), emp(2, '2026-05-10', 3000)], fornecedores: forn,
  licitacoes: [], contratos: [], sancoes: new Map([['12345678000199', s]]) }).filter((a) => a.regra === 'empresa_punida');

test('empresa punida: compra durante a punição nacional vale conferir, com fato e fonte', () => {
  const [a] = rodar([sancao({})]);
  assert.equal(a.severidade, 'atencao');
  assert.match(a.resumo, /Exemplo Serviços Ltda está no Cadastro de Empresas Inidôneas e Suspensas \(CEIS\)/);
  assert.match(a.resumo, /R\$\s?3\.000,00 dentro do período da punição/);
  assert.match(a.explicacao, /Controladoria-Geral da União/);
  assert.doesNotMatch(a.titulo + a.resumo, /fraude|desvio|superfatur/i);
});

test('empresa punida: punição de outro órgão não vira aviso; a da própria prefeitura vira', () => {
  assert.equal(rodar([sancao({ abrangencia: '', categoria: 'Suspensão' })]).length, 0);
  const [a] = rodar([sancao({ abrangencia: '', categoria: 'Suspensão', orgao: 'Prefeitura Municipal de Viadutos - RS' })]);
  assert.match(a.resumo, /aplicada pela própria prefeitura/);
  assert.equal(rodar([sancao({ inicio: '2020-01-01', fim: '2021-01-01' })]).length, 0);
});
