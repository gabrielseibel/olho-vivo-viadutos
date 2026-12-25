'use client';
// Pilha de detalhes dentro de uma gaveta: empresa → gasto → empresa… com botão Voltar.

import { useCallback, useMemo, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import type { Gasto } from '@/lib/types';
import { Esqueleto, useDados, useExtrato } from './Dados';
import { AcoesGasto, DetalheGasto, LinhaGasto } from './Gasto';
import { noPeriodo, periodo, brl, dataCurta, idade, int } from './format';
import { CATEGORIAS } from './labels';
import { Sheet } from './Sheet';
import { IconeCategoria, Selo, SeloSeveridade } from './ui';

export type Item =
  | { tipo: 'gasto'; id: string }
  | { tipo: 'empresa'; id: number }
  | { tipo: 'lista'; titulo: string; ids: string[] };

export function usePilha() {
  const [pilha, setPilha] = useState<Item[]>([]);
  return {
    pilha,
    abrir: useCallback((i: Item) => setPilha([i]), []),
    empilhar: useCallback((i: Item) => setPilha((p) => [...p, i]), []),
    voltar: useCallback(() => setPilha((p) => p.slice(0, -1)), []),
    fechar: useCallback(() => setPilha([]), []),
  };
}

export function Detalhes({ p }: { p: ReturnType<typeof usePilha> }) {
  const ds = useDados();
  const completo = useExtrato(p.pilha.length > 0 ? 'ja' : 'nunca');
  const porId = useMemo(() => new Map(ds.gastos.map((g) => [g.id, g])), [ds.gastos]);
  const topo = p.pilha[p.pilha.length - 1];
  const abrirGasto = (g: Gasto) => p.empilhar({ tipo: 'gasto', id: g.id });

  let titulo = '';
  let corpo = null;
  let rodape = null;
  if (topo?.tipo === 'gasto') {
    const g = porId.get(topo.id);
    titulo = g ? `Gasto nº ${g.numero}/${g.ano}` : 'Gasto';
    corpo = g ? <DetalheGasto g={g} alertas={ds.alertas} ds={ds} aoVerEmpresa={(id) => p.empilhar({ tipo: 'empresa', id })} /> : <p className="py-10 text-center text-suave">Gasto não encontrado.</p>;
    rodape = g ? <AcoesGasto g={g} ds={ds} /> : null;
  } else if (topo?.tipo === 'empresa') {
    const f = ds.fornecedores.find((x) => x.id === topo.id);
    titulo = 'Quem recebeu';
    const gastos = ds.gastos.filter((g) => g.fornecedorId === topo.id);
    const alertas = ds.alertas.filter((a) => a.fornecedorId === topo.id);
    corpo = f ? (
      <div>
        <p className="pt-1 text-[22px] font-extrabold leading-tight tracking-[-0.02em]">{f.nome}</p>
        {f.documento && <p className="num mt-1 text-[14px] text-suave">CNPJ {f.documento}</p>}
        <div className="mt-4 grid grid-cols-2 gap-2">
          <div className="rounded-2xl bg-fundo p-3.5">
            <p className="text-[13px] font-semibold text-suave">Reservado em {periodo(ds.resumo)}</p>
            <p className="num mt-1 text-[19px] font-extrabold">{brl(f.total)}</p>
          </div>
          {ds.qualidade.pagamentos ? (
            <div className="rounded-2xl bg-fundo p-3.5">
              <p className="text-[13px] font-semibold text-suave">Já transferido</p>
              <p className="num mt-1 text-[19px] font-extrabold">{brl(f.transferido)}</p>
            </div>
          ) : (
            <div className="rounded-2xl bg-fundo p-3.5">
              <p className="text-[13px] font-semibold text-suave">Gastos {noPeriodo(ds.resumo)}</p>
              <p className="num mt-1 text-[19px] font-extrabold">{int(f.qtd)}</p>
            </div>
          )}
        </div>
        <dl className="mt-3 divide-y divide-linha rounded-2xl border border-linha text-[14px]">
          {[
            ['Posição no ranking', `${f.posicao}º de ${ds.fornecedores.length}`],
            [`Gastos ${noPeriodo(ds.resumo)}`, int(f.qtd)],
            ['Sem licitação', f.semLicitacao ? brl(f.semLicitacao) : 'Nenhum'],
            ['Empresa aberta em', f.abertura ? `${dataCurta(f.abertura)} (há ${idade(f.abertura, ds.resumo.ultimoGasto)})` : 'Não informado'],
            ['Atividade', f.atividade ?? 'Não informada'],
            ['Cidade', f.cidade ?? 'Não informada'],
          ].map(([k, v]) => (
            <div key={k} className="flex items-start justify-between gap-4 px-4 py-3">
              <dt className="shrink-0 text-suave">{k}</dt>
              <dd className="text-right font-medium">{v}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {f.categorias.map((c) => (
            <Selo key={c}><IconeCategoria categoria={c} tamanho={18} /> {CATEGORIAS[c].curto}</Selo>
          ))}
        </div>
        {alertas.map((a) => (
          <div key={a.id} className={`mt-4 rounded-2xl p-4 ${a.severidade === 'atencao' ? 'bg-alerta-fundo/60' : 'bg-atencao-fundo/60'}`}>
            <SeloSeveridade s={a.severidade} />
            <p className="mt-2 text-[15px] font-bold">{a.titulo}</p>
            <p className="mt-1 text-[14px] leading-relaxed">{a.resumo}</p>
          </div>
        ))}
        {!!f.contratos?.length && (
          <section className="mt-5" aria-labelledby="contratos-empresa">
            <h3 id="contratos-empresa" className="text-[15px] font-bold">Contratos com a prefeitura</h3>
            <p className="mt-0.5 text-[13px] text-suave">
              {f.contratosTotal && f.contratosTotal > f.contratos.length ? `Os ${f.contratos.length} mais recentes de ${f.contratosTotal}` : `${f.contratos.length} ${f.contratos.length === 1 ? 'contrato' : 'contratos'}`} {f.contratos.length === 1 && !(f.contratosTotal && f.contratosTotal > 1) ? 'que valia' : 'que valiam'} em {ds.resumo.ano}.
            </p>
            <ul className="mt-2 divide-y divide-linha rounded-2xl border border-linha">
              {f.contratos.map((c) => (
                <li key={c.link} className="px-4 py-3">
                  <div className="flex items-start justify-between gap-3">
                    <p className="min-w-0 text-[14px] font-semibold leading-snug">{c.objeto || 'Objeto não informado'}</p>
                    <p className="num shrink-0 text-[14px] font-bold">{brl(c.valor)}</p>
                  </div>
                  <p className="mt-1 text-[13px] text-suave">
                    Contrato {c.numero}{c.assinatura ? `, assinado em ${dataCurta(c.assinatura)}` : ''}{c.fim ? `, vigência até ${dataCurta(c.fim)}` : ''}
                  </p>
                  <a href={c.link} target="_blank" rel="noopener" className="mt-1 inline-flex min-h-6 items-center text-[13px] font-semibold text-marca underline underline-offset-2">Ver contrato no PNCP</a>
                </li>
              ))}
            </ul>
            <p className="mt-1.5 text-[12px] text-suave">Fonte: Portal Nacional de Contratações Públicas (PNCP), onde a prefeitura publica os contratos.</p>
          </section>
        )}
        {!!f.punicoes?.length && (
          <section className="mt-5" aria-labelledby="punicoes-empresa">
            <h3 id="punicoes-empresa" className="text-[15px] font-bold">Punições em cadastros federais</h3>
            <ul className="mt-2 divide-y divide-linha rounded-2xl border border-linha">
              {f.punicoes.map((z, i) => (
                <li key={i} className="px-4 py-3">
                  <p className="text-[14px] font-semibold leading-snug">{z.categoria}</p>
                  <p className="mt-0.5 text-[13px] text-suave">
                    {z.orgao ? `Aplicada por ${z.orgao}` : 'Órgão não informado'}
                    {z.inicio ? `, de ${dataCurta(z.inicio)}` : ''}{z.fim ? ` a ${dataCurta(z.fim)}` : z.inicio ? ', sem data de fim' : ''}.
                  </p>
                  <p className={`mt-1 text-[13px] font-semibold ${z.alcanca ? 'text-alerta' : 'text-suave'}`}>
                    {z.alcanca ? 'Vale também para esta prefeitura.' : 'Vale só para o órgão que puniu, não para esta prefeitura.'}
                  </p>
                </li>
              ))}
            </ul>
            <p className="mt-1.5 text-[12px] text-suave">Fonte: CEIS e CNEP, da Controladoria-Geral da União (Portal da Transparência). Estar no cadastro não quer dizer que um gasto foi irregular.</p>
          </section>
        )}
        <h3 className="mb-1 mt-5 text-[15px] font-bold">Todos os gastos ({gastos.length})</h3>
        <ul className="-mx-5 divide-y divide-linha">{gastos.map((g) => <LinhaGasto key={g.id} g={g} aoAbrir={abrirGasto} mostrarData />)}</ul>
      </div>
    ) : null;
  } else if (topo?.tipo === 'lista') {
    titulo = topo.titulo;
    const gastos = topo.ids.map((id) => porId.get(id)).filter(Boolean) as Gasto[];
    const total = gastos.reduce((s, g) => s + g.reservado, 0);
    corpo = (
      <div>
        <p className="num pt-1 text-[26px] font-extrabold tracking-[-0.02em]">{brl(total)}</p>
        <p className="text-[14px] text-suave">{gastos.length} {gastos.length === 1 ? 'gasto' : 'gastos'}</p>
        <ul className="-mx-5 mt-3 divide-y divide-linha">{gastos.map((g) => <LinhaGasto key={g.id} g={g} aoAbrir={abrirGasto} mostrarData />)}</ul>
      </div>
    );
  }

  if (!completo && p.pilha.length > 0) {
    corpo = <Esqueleto dentro />;
    rodape = null;
  }
  return (
    <Sheet aberto={p.pilha.length > 0} aoFechar={p.fechar} titulo={titulo} rodape={rodape}>
      {p.pilha.length > 1 && (
        <button type="button" onClick={p.voltar} className="-ml-1 mb-2 inline-flex h-9 items-center gap-1 rounded-full pr-3 text-[14px] font-semibold text-marca">
          <ArrowLeft size={18} aria-hidden /> Voltar
        </button>
      )}
      {corpo}
    </Sheet>
  );
}
