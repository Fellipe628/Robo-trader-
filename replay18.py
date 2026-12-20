"""Replay 18.7 de pesquisa. Não altera o motor, as posições ou o Telegram."""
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

def executar(series, diarios, referencia, passo=30, func=avaliar, cache=None, faixa=None):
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
    filtros=Counter()
    recusados=[]
    if cache is None: cache={}
    for a,bs in series.items():
        for i,b in enumerate(bs):
            if faixa and not faixa[0]<=b['t']<faixa[1]: continue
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
            sinais.clear()
            def avaliar_uma(a,b,ds,idx,ctx):
                chave=(a,t)
                if chave not in cache:
                    cache[chave]=func(a,b,ds,idx,ctx)
                q=cache[chave]
                cont['CONSULTAS']+=1
                if 'percentil_atr' in q:
                    cont['COM_ATR']+=1
                    sinais[a]=q['percentil_atr']<=.30
                    if sinais[a]: baixa['avaliacoes']+=1
                else: sinais[a]=False
                return q.copy()
            aberto=any(a not in motor.CRIPTO for a in itens)
            ev,obs,_=motor.ciclo(s,t,d,{},aberto,avaliar_uma)
            for e in ev:
                a=e['ativo']
                if e['tipo']=='PLANO':
                    s['planos'][a]['baixa_atr']=sinais.get(a,False)
                    e['baixa_atr']=sinais.get(a,False)
                if e.get('baixa_atr'): baixa[e['tipo']]+=1
            for o in obs:
                if sinais.get(o['ativo']) and o['status'] in ('BLOQUEADO','AGUARDAR') and o['motivo']!='aguardar gatilho':
                    filtros[o['motivo']]+=1
                    if o['motivo']=='Falta confirmação compradora em 15 minutos.':
                        recusados.append((o['ativo'],t,'ATR baixo sem confirmação'))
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
    return dict(recusados=recusados,filtros=filtros,eventos=eventos,recusas=recusas,cont=cont,pos=s['pos'],abertas=flut,total=total,
                dd=queda,baixa=baixa,cancelamentos=motivos,ult=ult)

def reproduzir(series, diarios, referencia, passo=30, func=avaliar):
    r=executar(series,diarios,referencia,passo,func)
    return r['eventos'],r['cont'],r['pos']

def resumo(nome, r, detalhe=True):
    saidas=[x for x in r['eventos'] if x['tipo']=='SAIDA']
    bruto=sum((e['preco']-e['entrada'])*e['qtd'] for e in saidas)
    liq=sum(e['liquido'] for e in saidas)
    print('\n',nome,'| entradas',r['cont']['ENTRADA'],'| saídas',len(saidas),'| positivas',sum(e['liquido']>0 for e in saidas))
    print(f"R$ bruto fechado {bruto:+.2f} | custos {bruto-liq:.2f} | líquido fechado {liq:+.2f} | abertas {sum(r['abertas'].values()):+.2f} | soma dos blocos {r['total']:+.2f} | pior queda em um bloco {r['dd']:.2f}%")
    if 'por_bloco' in r:
        print('  Avaliações com ATR',r['cont']['COM_ATR'],'de',r['cont']['CONSULTAS'],'| com ATR por bloco',r['por_bloco'])
        if not r['cont']['COM_ATR']: print('::warning::Sem avaliação com ATR em '+nome)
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

def _segmentos(bs,inicio,fim,mostrar=True):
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
    return trechos,grades,precisa_b3,precisa_cr

def janela_continua(bs,inicio,fim,mostrar=True):
    trechos,grades,precisa_b3,precisa_cr=_segmentos(bs,inicio,fim,mostrar)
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

def blocos(bs,inicio,fim,mostrar=True):
    trechos,grades,b3,cr=_segmentos(bs,inicio,fim,mostrar)
    tempos={a:[b['t'] for b in barras if inicio<=b['t']<fim] for a,barras in bs.items()}
    faixas=[]
    for x,y in trechos:
        # Piso exploratório de duas horas observadas por mercado.
        if cr and y-x<8*900: continue
        if b3 and sum(x<=t<y for t in grades[True])<8: continue
        if any(bisect_right(ts,y-1)-bisect_right(ts,x-1-(3 if a in motor.CRIPTO else 7)*86400)<32
               for a,ts in tempos.items()): continue
        faixas.append((x,y))
    print('Blocos independentes aproveitados',len(faixas),'de',len(trechos))
    for bolsa in (True,False):
        if bolsa and b3 or not bolsa and cr:
            g=grades[bolsa]
            print('  Barras em blocos (inclui aquecimento)', 'B3' if bolsa else 'cripto',
                  sum(x<=t<y for x,y in faixas for t in g),'de',len(g))
    return faixas

def medir(eventos,series):
    """Auditoria após o bloco, sem devolver dados ao simulador."""
    precos={a:{b['t']+900:b['c'] for b in bs} for a,bs in series.items()}
    amostras=defaultdict(list)
    estados={}
    pendentes={}
    for i,e in enumerate(eventos):
        a=e['ativo']
        if e['tipo']=='PLANO': pendentes[a]=i
        elif e['tipo'] in ('CANCELADO','ENTRADA') and a in pendentes:
            j=pendentes.pop(a)
            if e['hora']>eventos[j]['hora']+3600: continue
            estados[j]='confirmado' if e['tipo']=='ENTRADA' else 'cancelado por '+e['motivo']
    for i,e in enumerate(eventos):
        tipo=e['tipo']
        if tipo not in ('PLANO','ENTRADA'): continue
        a=e['ativo']
        inicio=e['hora']
        p=e['preco']
        for minutos in (30,60,120):
            fim=inicio+60*minutos
            pontos=[precos[a].get(t) for t in range(inicio+900,fim+1,900)]
            valor=None
            if all(pontos):
                valor=100*(pontos[-1]*(1-motor.C)/(p*(1+motor.C))-1)
            amostras[tipo,minutos,'geral'].append(valor)
            if e.get('baixa_atr'): amostras[tipo,minutos,'ATR baixo no plano'].append(valor)
            if minutos==60 and tipo=='PLANO':
                amostras[tipo,minutos,estados.get(i,'pendente')].append(valor)
            if minutos==60 and tipo=='ENTRADA':
                amostras[tipo,minutos,e['estrategia']].append(valor)
    return amostras

def teste_posterior(eventos,series,recusados):
    """Janelas alinhadas à decisão. Todos os resultados são apenas descritivos."""
    precos={a:{b['t']+900:b['c'] for b in bs} for a,bs in series.items()}
    amostras=defaultdict(list)
    casos=[]
    for e in eventos:
        if e['tipo']=='ENTRADA':
            grupo='entrada'
        elif e['tipo']=='CANCELADO' and e['motivo'] in ('preço acima do limite','prazo'):
            grupo='acima do limite' if e['motivo']!='prazo' else 'prazo'
        else: continue
        casos.append((e['ativo'],e['hora'],grupo))
        if e.get('baixa_atr'): casos.append((e['ativo'],e['hora'],'ATR baixo no plano / '+grupo))
    casos.extend(recusados)
    for a,t,grupo in casos:
        for espera in (0,15):
            for minutos in (30,60,120):
                # Mesma duração de exposição para as duas hipóteses.
                valores=[precos[a].get(k) for k in range(t,t+(espera+minutos)*60+1,900)]
                v=None
                if all(valores):
                    p=valores[espera//15]
                    v=100*(valores[-1]*(1-motor.C)/(p*(1+motor.C))-1)
                amostras[grupo,espera,minutos].append(v)
    return amostras

def mostrar_posterior(r):
    print('  DEPOIS DA DECISÃO | positivo/observado, sem janela e média líquida')
    for grupo in sorted({k[0] for k in r['posterior']}):
        pares=[]
        for minutos in (30,60,120):
            cedo=r['posterior'][grupo,0,minutos]
            tarde=r['posterior'][grupo,15,minutos]
            dif=[b-a for a,b in zip(cedo,tarde,strict=True) if a is not None and b is not None]
            if dif: pares.append(f'{minutos}min n={len(dif)} {fmean(dif):+.3f} p.p.')
        print('  ',grupo,'| diferença média (+15 menos imediato), mesmos casos', ' | '.join(pares) or 'sem pares')
        for espera in (0,15):
            itens=[]
            for minutos in (30,60,120):
                vs=r['posterior'][grupo,espera,minutos]
                ok=[v for v in vs if v is not None]
                media=f'{fmean(ok):+.3f}%' if ok else 'n/d'
                itens.append(f'{minutos}min {sum(v>0 for v in ok)}/{len(ok)} faltam {len(vs)-len(ok)} {media}')
            print(f'  {grupo} | início +{espera}min | '+' | '.join(itens))

def auditoria(r):
    ev=r['eventos']
    print('  AUDITORIA | saldo de planos pendentes no fim dos blocos',
          sum(e['tipo']=='PLANO' for e in ev)-sum(e['tipo'] in ('ENTRADA','CANCELADO') for e in ev))
    print('  ATR baixo | filtros',r['filtros'].most_common(5),
          '| cancelamentos',dict(Counter(e['motivo'] for e in ev if e['tipo']=='CANCELADO' and e.get('baixa_atr'))))
    for (tipo,minutos,grupo),valores in sorted(r['amostras'].items()):
        bons=[v for v in valores if v is not None]
        media=f'{fmean(bons):+.3f}%' if bons else 'sem amostra'
        print(f'  {tipo} {grupo} +{minutos}min | positivos {sum(v>0 for v in bons)}/{len(bons)} | sem janela {len(valores)-len(bons)} | média líquida {media}')

def simular_blocos(bs,ds,faixas,passo,cache,func=avaliar):
    conjunto=dict(eventos=[],abertas={},ult={},total=0.,dd=0.,saldos=[],por_bloco=[],posterior=defaultdict(list),amostras=defaultdict(list))
    contadores=('filtros','recusas','cont','baixa','cancelamentos')
    conjunto.update({k:Counter() for k in contadores})
    for n,(x,y) in enumerate(faixas,1):
        # Apenas histórico como aquecimento. Nenhum estado financeiro herdado.
        ref={a:[b for b in v if x-(3 if a in motor.CRIPTO else 7)*86400<=b['t']<y]
             for a,v in bs.items()}
        ser={a:v for a,v in ref.items() if a!='IBOV'}
        r=executar(ser,ds,ref,passo,func,cache,(x,y))
        trecho=_recortar(ser,(x,y))
        for chave,valores in teste_posterior(r['eventos'],trecho,r['recusados']).items():
            conjunto['posterior'][chave].extend(valores)
        for chave,valores in medir(r['eventos'],trecho).items():
            conjunto['amostras'][chave].extend(valores)
        conjunto['por_bloco'].append(r['cont']['COM_ATR'])
        for k in contadores: conjunto[k].update(r[k])
        conjunto['eventos'].extend(r['eventos'])
        conjunto['saldos'].append(r['total'])
        conjunto['total']+=r['total']
        conjunto['dd']=max(conjunto['dd'],r['dd'])
        for a,v in r['abertas'].items():
            chave=f'{a} (bloco {n})'
            conjunto['abertas'][chave]=v
            conjunto['ult'][chave]=r['ult'][a]
    return conjunto

def comparar(nome,bs,ds,faixas,passos):
    cache={}
    for passo in passos:
        r=simular_blocos(bs,ds,faixas,passo,cache)
        resumo(f'{nome} {passo}',r)
        auditoria(r)
        mostrar_posterior(r)

# Hipótese fixada em 20/12. Só afeta o segundo braço do replay B3.
CORTE=int(datetime(2026,12,21,tzinfo=motor.BR).timestamp())

def filtrar_forca(ativo,q):
    if ativo in motor.CRIPTO or not q['apto']: return q
    rel=q.get('relativa')
    if rel is None or not -float('inf')<rel<float('inf'): return dict(q,apto=False,motivo='IBOV ausente ou inválido')
    if rel>=.001: return q
    return dict(q,apto=False,motivo='Sem vantagem confirmada de 0,10 p.p. sobre o IBOV')

def candidato(ativo,*args):
    return filtrar_forca(ativo,avaliar(ativo,*args))

def separar(faixas):
    return [(nome,[(max(a,x),min(b,y)) for x,y in faixas if max(a,x)<min(b,y)])
            for nome,a,b in [('exploratório',0,CORTE),('prospectivo',CORTE,2**62)]]

def ensaio_b3(bs,ds,faixas):
    print('\nCOMPARAÇÃO B3 30 MIN | A atual x B força relativa mínima de 0,10 p.p.')
    print('Mesmos blocos e custos, caixa reiniciada. Corte em 21/12/2026 BRT. Sem escolha automática.')
    for periodo,partes in separar(faixas):
        partes=[(x,y) for x,y in partes if sum(1 for _ in _esperadas(x,y,True))>=8
                and all(sum(x-7*86400<=b['t']<y for b in barras)>=32 for barras in bs.values())]
        if not partes:
            print(periodo,'sem blocos')
            continue
        print(periodo,len(partes),'blocos')
        resultados=[]
        for nome,func in [('A',avaliar),('B',candidato)]:
            r=simular_blocos(bs,ds,partes,30,{},func)
            resultados.append(r)
            if nome=='B':
                print('  Recusas B por índice ausente',r['recusas']['IBOV ausente ou inválido'],
                      '| força insuficiente',r['recusas']['Sem vantagem confirmada de 0,10 p.p. sobre o IBOV'])
            saidas=[e for e in r['eventos'] if e['tipo']=='SAIDA']
            n=r['cont']['ENTRADA']
            print(nome,'planos',r['cont']['PLANO'],'entradas',n,'positivas/saídas',
                  f"{sum(e['liquido']>0 for e in saidas)}/{len(saidas)}",
                  'abertas',len(r['abertas']),'entradas ATR baixo',r['baixa']['ENTRADA'])
            print(f"  fechado R$ {sum(e['liquido'] for e in saidas):+.2f} | abertas R$ {sum(r['abertas'].values()):+.2f} | soma R$ {r['total']:+.2f} | pior queda por bloco {r['dd']:.2f}%")
            janela=r['amostras']['ENTRADA',60,'geral']
            ok=[v for v in janela if v is not None]
            print('  após 60 min sem stop/alvo',f'{fmean(ok):+.3f}%' if ok else 'sem amostra',
                  'avaliáveis',len(ok),'de',n)
        a,b=resultados
        delta=[y-x for x,y in zip(a['saldos'],b['saldos'],strict=True)]
        print('B menos A | blocos melhores',sum(v>1e-8 for v in delta),
              'piores',sum(v< -1e-8 for v in delta),'iguais',sum(abs(v)<=1e-8 for v in delta),
              f'| diferença somada R$ {sum(delta):+.2f}')
        if not b['cont']['ENTRADA']: print('B sem entradas. Nenhuma evidência de acerto.')

def main():
    fim=int(datetime.now(timezone.utc).timestamp())//900*900
    inicio=fim-30*86400
    print('18.7 | 30 dias BRT',motor.local(inicio).isoformat(),'até',motor.local(fim).isoformat())
    print('Fechamentos, sem macro, notícias, atraso ou execução intrabar. Custo por lado',motor.C)
    print('PESQUISA PARCIAL | R$ 500 reiniciados por bloco. Sem rentabilidade mensal.')
    print('Lacunas separam operações. Indicadores usam barras anteriores disponíveis, inclusive antes de lacunas.')
    print('Mínimo de 8 barras por mercado no bloco. Abertas marcadas no último preço, sem venda fictícia.')
    print('Auditoria posterior em 30/60/120 min desde cada fechamento, com custos, sem stop ou alvo.')
    print('PLANO é hipótese sem confirmação. ENTRADA parte da compra simulada. Médias por evento, janelas podem se sobrepor.')
    print('Grupos de planos em 60 min usam o estado até esse instante. Sem janela inclui blocos interrompidos.')
    print('Sem janela = fim de bloco ou falta de barra. Não somar cenários.')
    print('DEPOIS DA DECISÃO parte do preço observado ao entrar, cancelar ou recusar, e repete com atraso de 15 min.')
    print('Somente referência hipotética, sem ordens ou limites de capital. Cada prazo conta desde o início indicado.')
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
        bs=_recortar(bs,(inicio,fim))
        faixas=blocos(bs,inicio,fim)
        curtos={a:len(v) for a,v in ds.items() if len(v)<24}
        if curtos: print('Histórico diário insuficiente',curtos)
        if not faixas: print('Sem blocos utilizáveis em',mercado)
        if not faixas or curtos:
            problemas.append(mercado)
            continue
        tudo.update(bs); dias.update(ds)
        comparar(mercado,bs,ds,faixas,(30,'misto',15))
        if bolsa: ensaio_b3(bs,ds,faixas)
    if not tudo: raise SystemExit('Nenhum mercado avaliável.')
    if problemas:
        print('::warning::Carteira conjunta suspensa. Sem dados suficientes em '+str(problemas))
        return
    print('\nCARTEIRA CONJUNTA POR BLOCO | Grade aproximada, sem atrasos do GitHub.')
    faixas=blocos(tudo,inicio,fim,False)
    if not faixas:
        print('::warning::Sem blocos conjuntos suficientes. Não comparar agendas.')
        return
    comparar('Conjunta',tudo,dias,faixas,('agenda30','agenda15'))

if __name__=='__main__': main()
