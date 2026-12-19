"""Replay de barras fechadas, independente do registro de sinais. Sem Telegram."""
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timezone
import dados18
import motor18
from sinais18 import avaliar

def reproduzir(series, diarios, referencia, passo=30, func=avaliar):
    if passo not in (15,30): raise ValueError('Intervalo inválido')
    s=None
    eventos=[]
    registros=Counter()
    por_t={}
    datas={a:[b['t'] for b in bs] for a,bs in diarios.items()}
    refs={a:[b['t'] for b in bs] for a,bs in referencia.items()}
    for a,bs in series.items():
        for i,b in enumerate(bs):
            t=b['t']+900
            if a not in motor18.CRIPTO and not dados18.sessao(datetime.fromtimestamp(t,timezone.utc)): continue
            if t%(passo*60): continue
            por_t.setdefault(t,{})[a]=i
    for t,itens in sorted(por_t.items()):
        if s is None: s=motor18.inicial(t)
        d={}
        for a,i in itens.items():
            br=a not in motor18.CRIPTO
            ref='IBOV' if br else 'BTC'
            dia=(t-(10800 if br else 0))//86400*86400+(10800 if br else 0)
            j=bisect_right(datas.get(a,[]),dia-1)
            k=bisect_right(refs.get(ref,[]),t-900)
            d[a]=dict(preco=series[a][i]['c'],timestamp=t,barras=series[a][max(0,i-399):i+1],
                      dias=diarios.get(a,[])[max(0,j-200):j],
                      indice=referencia.get(ref,[])[max(0,k-8):k] if a!='BTC' else [],macro=0.)
        ev,obs,_=motor18.ciclo(s,t,d,{},dados18.sessao(datetime.fromtimestamp(t,timezone.utc)),func)
        eventos.extend(ev)
        registros.update(o['status'] for o in obs)
    return eventos,registros,(s or {}).get('pos',{})

def main():
    t=int(datetime.now(timezone.utc).timestamp())
    print('Teste experimental no último mês. Sem notícias, macro, leilões ou preenchimento intrabar.')
    for mercado,ativos in [('B3',[a for a in motor18.ATIVOS if a not in motor18.CRIPTO]),('Cripto',list(motor18.CRIPTO))]:
        tickers={a:dados18._ticker(a) for a in ativos}
        if mercado=='B3': tickers['IBOV']='^BVSP'
        tarefas=[(v,'15m','1mo') for v in tickers.values()]+[(tickers[a],'1d','1y') for a in ativos]
        res=dados18._lote(tarefas)
        if res.get('limite'): raise SystemExit('Limite do provedor. Encerrei o teste.')
        bs={a:dados18._barras(res.get((v,'15m','1mo')),t,mercado=='B3') for a,v in tickers.items()}
        ds={a:dados18._barras(res.get((tickers[a],'1d','1y')),t,mercado=='B3',True) for a in ativos}
        faltas=[a for a in ativos if len(bs[a])<32 or len(ds[a])<24]
        print(mercado,'barras por ativo', {a:len(b) for a,b in bs.items()})
        if faltas or (mercado=='B3' and not bs['IBOV']):
            raise SystemExit('Histórico incompleto, sem comparação válida. '+str(faltas))
        for passo in (30,15):
            ev,obs,abertas=reproduzir({a:bs[a] for a in ativos},ds,bs,passo)
            saidas=[x for x in ev if x['tipo']=='SAIDA']
            print(passo,'minutos',dict(obs),'| Abertas excluídas do saldo',list(abertas))
            if not saidas: print('Sem saídas avaliáveis.'); continue
            for grupo in ['todas']+sorted({x['estrategia'] for x in saidas}):
                v=[x['liquido'] for x in saidas if grupo=='todas' or x['estrategia']==grupo]
                print(grupo,'| lucro em',sum(x>0 for x in v),'de',len(v),'| encerrado líquido R$',round(sum(v),2))

if __name__=='__main__': main()
