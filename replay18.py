"""Replay 18.3 de pesquisa. Não altera o motor, as posições ou o Telegram."""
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
    recusas=Counter()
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
            recusas.update(o['motivo'] for o in obs if o['status'] in ('BLOQUEADO','AGUARDAR'))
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
    return dict(eventos=eventos,recusas=recusas,cont=cont,pos=s['pos'],abertas=flut,total=total,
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
    print('  Avaliações em espera ou bloqueadas, cinco motivos principais',r.get('recusas',Counter()).most_common(5))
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

def _esperadas(inicio, fim, bolsa):
    """Aberturas das barras completas em [inicio,fim), segundos UTC."""
    for t in range(inicio,fim,900):
        if not bolsa or (dados18.sessao(motor.local(t)) and dados18.sessao(motor.local(t+899))):
            yield t

def janela_continua(bs,inicio,fim,mostrar=True):
    # Seleção só por disponibilidade, nunca por retorno. Empate favorece o trecho recente.
    grades={False:list(_esperadas(inicio,fim,False)),True:list(_esperadas(inicio,fim,True))}
    faltas=set()
    for ativo,barras in bs.items():
        grade_local=grades[ativo not in motor.CRIPTO]
        tempos=[b['t'] for b in barras if inicio<=b['t']<fim]
        if tempos!=sorted(set(tempos)) or any(t%900 for t in tempos):
            raise ValueError('Horários repetidos, fora de ordem ou desalinhados em '+ativo)
        ausentes=sorted(set(grade_local)-set(tempos))
        faltas.update(ausentes)
        if mostrar:
            detalhe=''
            if ausentes:
                blocos=[]
                for t in ausentes:
                    if not blocos or blocos[-1][1]!=t: blocos.append([t,t+900])
                    else: blocos[-1][1]+=900
                x,y=max(blocos,key=lambda z:z[1]-z[0])
                detalhe=f' | maior bloco ausente {motor.local(x):%d/%m %H:%M} a {motor.local(y):%d/%m %H:%M} BRT'
            print(f'  {ativo} | {len(grade_local)-len(ausentes)}/{len(grade_local)} | faltam {len(ausentes)}'+detalhe)
    precisa_b3=any(a not in motor.CRIPTO for a in bs)
    precisa_cr=any(a in motor.CRIPTO for a in bs)
    g=grades[not precisa_cr]
    # Recortes separados: nenhum plano ou posição é transferido por cima de lacunas.
    trechos=[]
    anterior_faltou=True
    for t in g:
        if t in faltas:
            anterior_faltou=True
            continue
        if not trechos or anterior_faltou:
            trechos.append([t,t+900])
        else: trechos[-1][1]=t+900
        anterior_faltou=False
    def peso(par):
        x,y=par
        n_b3=sum(x<=t<y for t in grades[True]) if precisa_b3 else 0
        n_cr=(y-x)//900 if precisa_cr else 0
        if (precisa_b3 and n_b3<32) or (precisa_cr and n_cr<32): return (0,0)
        return (n_b3+n_cr,y)
    escolha=max(trechos,key=peso,default=None)
    if not escolha or not peso(escolha)[0]: return None
    x,y=escolha
    if mostrar:
        print('  Recorte comum contínuo BRT',motor.local(x).isoformat(),'até',motor.local(y).isoformat())
        print('  Barras no recorte', {a:sum(x<=b['t']<y for b in v) for a,v in bs.items()})
    return x,y

def _recortar(bs,faixa):
    x,y=faixa
    return {a:[b for b in v if x<=b['t']<y] for a,v in bs.items()}

def _mes_mb(ticker,fim):
    # Evita paginar a partir da barra mais antiga de uma resposta irregular.
    if ticker not in ('BTC-BRL','ETH-BRL'): raise ValueError('Moeda incorreta')
    pontos={}
    for inicio in range(fim-30*86400,fim,5*86400):
        final=inicio+5*86400
        bloco=dados18._mb_get('candles',symbol=ticker,resolution='15m',to=final-1,**{'from':inicio})
        if not isinstance(bloco,dict) or not all(isinstance(bloco.get(k),list) for k in 'tohlcv'):
            raise ValueError('Resposta MB inválida '+ticker)
        if len({len(bloco[k]) for k in 'tohlcv'})!=1: raise ValueError('Barras truncadas '+ticker)
        for i,valor in enumerate(bloco['t']):
            ts=dados18._segundos(valor)
            if inicio<=ts<final:
                if ts in pontos: raise ValueError('Barra MB duplicada '+ticker)
                pontos[ts]=[bloco[k][i] for k in 'ohlcv']
    tempos=sorted(pontos)
    q={k:[pontos[t][i] for t in tempos] for i,k in enumerate(('open','high','low','close','volume'))}
    return dados18._barras({'timestamp':tempos,'indicators':{'quote':[q]}},fim,False)

def main():
    fim=int(datetime.now(timezone.utc).timestamp())//900*900
    inicio=fim-30*86400
    print('18.3 | 30 dias BRT',motor.local(inicio).isoformat(),'até',motor.local(fim).isoformat())
    print('Fechamentos, sem macro, notícias, atraso ou execução intrabar. Custo por lado',motor.C)
    tudo={}; dias={}; problemas=[]
    for mercado,ativos in [('B3',[a for a in motor.ATIVOS if a not in motor.CRIPTO]),('Cripto',list(motor.CRIPTO))]:
        bolsa=mercado=='B3'
        tickers={a:dados18._ticker(a) for a in ativos}
        if bolsa: tickers['IBOV']='^BVSP'
        tarefas=[(tickers[a],'1d','1y') for a in ativos]
        if bolsa: tarefas+=[(v,'15m','1mo') for v in tickers.values()]
        res=dados18._lote(tarefas)
        if res.get('limite'): raise SystemExit('Limite do provedor. Teste interrompido.')
        bs={a:(dados18._barras(res.get((v,'15m','1mo')),fim,True) if bolsa else _mes_mb(v,fim))
            for a,v in tickers.items()}
        ds={a:dados18._barras(res.get((tickers[a],'1d','1y')),fim,bolsa,True) for a in ativos}
        print('\nCOBERTURA',mercado)
        faixa=janela_continua(bs,inicio,fim)
        if not faixa or any(len(v)<24 for v in ds.values()):
            print('Sem trecho contínuo suficiente ou histórico diário insuficiente:',mercado)
            problemas.append(mercado)
            continue
        tudo.update(bs); dias.update(ds)
        ref=_recortar(bs,faixa)
        ser={a:ref[a] for a in ativos}
        cache={}
        for passo in (30,'misto',15):
            resumo(f'{mercado} {passo}',executar(ser,ds,ref,passo,cache=cache))
    if problemas: raise SystemExit('Carteira conjunta suspensa por dados incompletos: '+str(problemas))
    print('\nCARTEIRA ÚNICA | R$ 500. Grade aproximada, sem atrasos do GitHub.')
    faixa=janela_continua(tudo,inicio,fim,False)
    if not faixa: raise SystemExit('Sem sobreposição contínua válida. Não comparar agendas.')
    print('Recorte conjunto BRT',motor.local(faixa[0]).isoformat(),'até',motor.local(faixa[1]).isoformat())
    ref=_recortar(tudo,faixa)
    cache={}
    for p in ('agenda30','agenda15'):
        resumo(p,executar({a:ref[a] for a in motor.ATIVOS},dias,ref,p,cache=cache))

if __name__=='__main__': main()
