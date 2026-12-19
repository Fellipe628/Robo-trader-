"""Replay 18.2 de pesquisa. Não altera o motor, as posições ou o Telegram."""
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timezone
from math import isclose
from statistics import fmean
import dados18
import motor18 as motor
from sinais18 import avaliar

def grade(t, rapido=False):
    """Aproximação do cron no fechamento anterior, sem atraso adicional."""
    d = datetime.fromtimestamp(t,timezone.utc)
    if d.weekday()<5 and 13<=d.hour<=20:
        return d.minute in ((0,15,30,45) if rapido else (0,30))
    return d.minute==0 and d.hour%2==0

def executar(series, diarios, referencia, passo=30, func=avaliar, cache=None):
    if passo not in (15,30,'misto','agenda30','agenda15'):
        raise ValueError('Intervalo inválido')
    s=None
    eventos=[]
    cont=Counter()
    motivos=Counter()
    por_t=defaultdict(dict)
    datas={a:[b['t'] for b in bs] for a,bs in diarios.items()}
    refs={a:[b['t'] for b in bs] for a,bs in referencia.items()}
    ult={}
    pico=motor.INICIAL
    queda=0.
    baixa=Counter()
    sinais={}
    if cache is None: cache={}
    for a,bs in series.items():
        for i,b in enumerate(bs):
            t=b['t']+900
            if a not in motor.CRIPTO and not dados18.sessao(datetime.fromtimestamp(t,timezone.utc)): continue
            por_t[t][a]=i
    for t,itens in sorted(por_t.items()):
        if s is None: s=motor.inicial(t)
        for a,i in itens.items():
            ult[a]=(t,series[a][i]['c'])
        extra=t%1800!=0
        usar = (grade(t,passo=='agenda15') if passo in ('agenda30','agenda15')
                else passo!=30 or not extra)
        d={}
        if usar:
            for a,i in itens.items():
                if passo=='misto' and extra and a not in s['pos']: continue
                br=a not in motor.CRIPTO
                ref='IBOV' if br else 'BTC'
                fuso=10800 if br else 0
                dia=(t-fuso)//86400*86400+fuso
                j=bisect_right(datas.get(a,[]),dia-1)
                k=bisect_right(refs.get(ref,[]),t-900)
                d[a]=dict(preco=series[a][i]['c'],timestamp=t,barras=series[a][max(0,i-399):i+1],
                          dias=diarios.get(a,[])[max(0,j-200):j],
                          indice=referencia.get(ref,[])[max(0,k-8):k] if a!='BTC' else [],macro=0.)
        if d:
            def avaliar_uma(a,b,ds,idx,ctx):
                chave=(a,t)
                if chave not in cache:
                    cache[chave]=func(a,b,ds,idx,ctx)
                q=cache[chave]
                if 'percentil_atr' in q:
                    sinais[a]=q['percentil_atr']<=.30
                    if sinais[a]: baixa['avaliacoes']+=1
                else: sinais[a]=False
                return q.copy()
            ev,obs,_=motor.ciclo(s,t,d,{},dados18.sessao(datetime.fromtimestamp(t,timezone.utc)),avaliar_uma)
            for e in ev:
                a=e['ativo']
                if e['tipo']=='PLANO':
                    s['planos'][a]['baixa_atr']=sinais.get(a,False)
                    e['baixa_atr']=sinais.get(a,False)
                if e.get('baixa_atr'): baixa[e['tipo']]+=1
            eventos.extend(ev)
            cont.update(o['status'] for o in obs)
            motivos.update(e['motivo'] for e in ev if e['tipo']=='CANCELADO')
        # Marcação a cada barra, nos mesmos instantes para todas as variantes.
        valor=s['caixa']+sum(x['qtd']*ult[a][1]*(1-motor.C) for a,x in s['pos'].items())
        pico=max(valor,pico)
        queda=max(queda,100*(pico-valor)/pico)
    s=s or motor.inicial(0)
    flut={a:x['qtd']*ult[a][1]*(1-motor.C)-x['gasto'] for a,x in s['pos'].items()}
    fechado=sum(x['liquido'] for x in eventos if x['tipo']=='SAIDA')
    total=fechado+sum(flut.values())
    assert isclose(total,s['caixa']+sum(x['qtd']*ult[a][1]*(1-motor.C) for a,x in s['pos'].items())-motor.INICIAL,abs_tol=1e-6)
    return dict(eventos=eventos,cont=cont,pos=s['pos'],abertas=flut,total=total,
                dd=queda,baixa=baixa,cancelamentos=motivos,ult=ult)

def reproduzir(series, diarios, referencia, passo=30, func=avaliar):
    r=executar(series,diarios,referencia,passo,func)
    return r['eventos'],r['cont'],r['pos']

def resumo(nome, r, detalhe=True):
    saidas=[x for x in r['eventos'] if x['tipo']=='SAIDA']
    bruto=sum((e['preco']-e['entrada'])*e['qtd'] for e in saidas)
    liq=sum(e['liquido'] for e in saidas)
    print('\n',nome,'| entradas',r['cont']['ENTRADA'],'| saídas',len(saidas),'| positivas',sum(e['liquido']>0 for e in saidas))
    print(f"R$ bruto fechado {bruto:+.2f} | custos {bruto-liq:.2f} | líquido fechado {liq:+.2f} | abertas {sum(r['abertas'].values()):+.2f} | TOTAL {r['total']:+.2f} | queda máxima {r['dd']:.2f}%")
    for a,v in r['abertas'].items():
        print('  Aberta',a,round(v,2),'até',motor.local(r['ult'][a][0]).isoformat())
    print('  Planos',r['cont']['PLANO'],'| cancelamentos',dict(r['cancelamentos']),'| saídas',dict(Counter(x['motivo'] for x in saidas)))
    print('  ATR baixo na criação do plano',dict(r['baixa']),'| fechado R$',round(sum(e['liquido'] for e in saidas if e.get('baixa_atr')),2))
    if not saidas: print('  Nenhuma saída avaliável.'); return
    stop=[e for e in saidas if e['motivo']=='stop' and e['preco']<e['stop']]
    print('  Saídas abaixo do stop',len(stop),'| diferença bruta R$',round(sum((e['stop']-e['preco'])*e['qtd'] for e in stop),2))
    if not detalhe: return
    for chave in ('estrategia','ativo'):
        for g in sorted({x[chave] for x in saidas}):
            v=[e['liquido'] for e in saidas if e[chave]==g]
            print(f"  {g} | {sum(x>0 for x in v)}/{len(v)} positivas | R$ {sum(v):+.2f} | média {fmean(v):+.2f}")
    for e in sorted(saidas,key=lambda x:x['liquido'])[:3]:
        if e['liquido']<0:
            print('  Perda',e['ativo'],e['estrategia'],motor.local(e['abertura']).isoformat(),'→',motor.local(e['hora']).isoformat(),e['motivo'],round(e['liquido'],2))

def main():
    t=int(datetime.now(timezone.utc).timestamp())
    print('18.2 | Preços de fechamento. Sem macro, notícias, atraso ou execução dentro da barra. Custo por lado',motor.C)
    tudo={}; dias={}; refs={}; cache={}
    for mercado,ativos in [('B3',[a for a in motor.ATIVOS if a not in motor.CRIPTO]),('Cripto',list(motor.CRIPTO))]:
        tickers={a:dados18._ticker(a) for a in ativos}
        if mercado=='B3': tickers['IBOV']='^BVSP'
        tarefas=[(v,'15m','1mo') for v in tickers.values()]+[(tickers[a],'1d','1y') for a in ativos]
        res=dados18._lote(tarefas)
        if res.get('limite'): raise SystemExit('Limite do provedor. Teste interrompido.')
        bs={a:dados18._barras(res.get((v,'15m','1mo')),t,mercado=='B3') for a,v in tickers.items()}
        ds={a:dados18._barras(res.get((tickers[a],'1d','1y')),t,mercado=='B3',True) for a in ativos}
        print('\n',mercado,'barras', {a:len(b) for a,b in bs.items()})
        if any(len(bs[a])<32 or len(ds[a])<24 for a in ativos) or (mercado=='B3' and not bs['IBOV']):
            raise SystemExit('Histórico incompleto. Sem comparação válida.')
        ser={a:bs[a] for a in ativos}
        tudo.update(ser); dias.update(ds); refs.update(bs)
        print('Janela BRT das barras',motor.local(min(b[0]['t'] for b in ser.values())).isoformat(),motor.local(max(b[-1]['t'] for b in ser.values())+900).isoformat())
        for passo in (30,'misto',15):
            resumo(f'{mercado} {passo}',executar(ser,ds,bs,passo,cache=cache))
    print('\nCarteira única R$ 500. Agenda aproximada pelo fechamento anterior aos 7/22/37/52 minutos. Sem atrasos do GitHub.')
    for p in ('agenda30','agenda15'):
        resumo(p,executar(tudo,dias,refs,p,cache=cache),False)

if __name__=='__main__': main()
