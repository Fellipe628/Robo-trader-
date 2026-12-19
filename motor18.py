"""Motor exclusivamente simulado. Caixa em BRL e timestamps UTC em segundos."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from dados18 import sessao
from math import floor, isfinite

BR = ZoneInfo("America/Sao_Paulo")
CRIPTO = ("BTC", "ETH")
ATIVOS = "PETR4 VALE3 ITUB4 BBAS3 WEGE3 ITSA4 BBDC4 B3SA3 PRIO3 ABEV3 BTC ETH".split()
C = .0015
INICIAL = 500.

def local(t):
    return datetime.fromtimestamp(t, BR)

def inicial(t):
    return dict(versao=18, inicio=t, caixa=INICIAL, pos={}, planos={}, vistos={},
                descanso={}, avisos={}, outbox=[], sequencia=0, ultimos={})

def valido(p):
    return isinstance(p,(float,int)) and isfinite(p) and p>0

def checar(s):
    if s['versao']!=18 or not valido(s['inicio']) or not 0<=s['caixa']<1e10:
        raise ValueError('Estado inválido. Recupere a versão anterior.')
    if s['pos'].keys() & s['planos'].keys() or len(s['pos'])>3:
        raise ValueError('Posições incompatíveis')
    for grupo in ('pos','planos'):
        for a,x in s[grupo].items():
            if a not in ATIVOS or x['ativo']!=a or not 0<x['stop']<x['alvo'] or not valido(x['alvo']):
                raise ValueError('Ativo ou níveis inválidos')
            if grupo=='pos' and not all(valido(x[k]) for k in ('entrada','qtd','abertura','gasto')):
                raise ValueError('Posição inválida')

def limites(g,st,al):
    # Exigir ganho líquido / perda com custos >= 1,15 até no teto aceito.
    teto = (al+1.15*st)*(1-C)/((1+1.15)*(1+C))
    return floor(min(teto,g+.2*(g-st))*100+1e-8)/100

def tamanho(s,a,p,st):
    patrimonio=s['caixa']+sum(x['gasto'] for x in s['pos'].values())
    risco=max(0,sum((x['entrada']*(1+C)-x['stop']*(1-C))*x['qtd']
                    for x in s['pos'].values() if x['stop']<x['entrada']*(1+C)/(1-C)))
    verba=min(.01*patrimonio,.025*patrimonio-risco)
    if len(s['pos'])>=3 or verba<=0 or p<=st: return 0
    n=min(min(.3*patrimonio,s['caixa'])/(p*(1+C)),verba/(p*(1+C)-st*(1-C)))
    return floor(n*1e8)/1e8 if a in CRIPTO else floor(n)

def ciclo(s,t,dados,contextos,aberto,avaliar,pausa=False):
    checar(s)
    eventos,obs=[],[]
    m=dict(hora=t,ciclos=1,lacunas=0,falhas=0,bloqueios=0,b3=int(aberto),b3_validos=0,validos=0)
    for mercado,intervalo in [('cripto',10800),('b3',2100)]:
        if mercado=='b3' and not aberto: continue
        ant=s['ultimos'].get(mercado)
        if ant and t-ant>intervalo and (mercado=='cripto' or local(ant).date()==local(t).date()):
            m['lacunas']+=1
        s['ultimos'][mercado]=t
    # Primeiro proteger posições, depois confirmar planos e priorizar novos candidatos.
    for a in sorted(ATIVOS,key=lambda a:0 if a in s['pos'] else 1 if a in s['planos'] else 2):
        cr=a in CRIPTO
        x=s['pos'].get(a)
        plano=s['planos'].get(a)
        d=dados.get(a) or {}
        p=d.get('preco')
        ct=d.get('timestamp') or 0
        if not valido(ct): ct=0
        ct=int(ct)
        if not valido(p): p=None
        ctx=contextos.get(a) or {}
        risco=ctx.get('risco',0)
        ant=s['vistos'].get(a,0)
        gap=bool(ant and (cr or local(ant).date()==local(t).date()) and (ct or t)-ant>(10800 if cr else 2100))
        def emitir(tipo,obj,motivo,**extra):
            s['sequencia']+=1
            e=dict(obj)
            e.update(tipo=tipo,ativo=a,hora=t,cotacao=ct or t,preco=p,motivo=motivo,
                     gap=gap,id=s['sequencia'],**extra)
            eventos.append(e)
            return e
        def cancelar(raz):
            emitir('CANCELADO',s['planos'].pop(a),raz)
        if not cr and not aberto:
            if plano: cancelar('fora do pregão')
            continue
        expirado=plano and (pausa or t>=plano['validade'] or risco>=2)
        if expirado: cancelar('pausa' if pausa else 'prazo' if t>=plano['validade'] else 'risco')
        if not p or not 0<=t-ct<=1200 or ct<=ant or (not cr and
             (local(ct).date()!=local(t).date() or local(ct).hour<10)):
            m['falhas']+=1
            if x and (a not in s['avisos'] or t-s['avisos'][a]>=21600):
                emitir('FALHA',x,'cotação inválida')
                s['avisos'][a]=t
            continue
        s['avisos'].pop(a,None)
        s['vistos'][a]=ct
        m['validos']+=1
        m['b3_validos']+=int(not cr)
        linha=dict(hora=t,cotacao=ct,ativo=a,preco=p,status='AGUARDAR',risco=risco,
                   macro=d.get('macro',0),apto=False,estrategia='-',regime='-',motivo='sem padrão',
                   radar=bool(ctx.get('disponivel')),contexto=ctx.get('motivo','')[:120])
        obs.append(linha)
        if x:
            linha.update(status='ABERTO',estrategia=x['estrategia'],regime=x['regime'],motivo='monitorar')
            raz='stop' if p<=x['stop'] else 'alvo' if p>=x['alvo'] else 'prazo' if t-x['abertura']>=7*86400 else ''
            if raz:
                receita=x['qtd']*p*(1-C)
                liq=receita-x['gasto']
                s['caixa']+=receita
                emitir('SAIDA',x,raz,liquido=liq,retorno=100*liq/x['gasto'])
                del s['pos'][a]
                s['descanso'][a]=t+21600
                linha.update(status='SAIDA',motivo=raz)
            elif p>=x['entrada']+x['distancia']:
                novo=max(x['entrada']*(1+C)/(1-C),p-1.25*x['distancia'])
                novo=floor(novo*100)/100
                if novo<p and novo>=x['stop']+.25*x['distancia']:
                    x['stop']=novo
                    emitir('STOP',x,'proteção de ganho')
            continue
        if expirado:
            linha.update(status='CANCELADO',motivo=eventos[-1]['motivo'])
            continue
        if plano:
            linha.update(estrategia=plano['estrategia'],regime=plano['regime'],motivo='aguardar gatilho')
            if ct<=plano['hora']: continue
            raz='stop' if p<=plano['stop'] else 'preço acima do limite' if p>plano['limite'] else ''
            if p>=plano['gatilho'] and not raz:
                mudou=risco>plano['risco'] or d.get('macro',0)<=-.6<plano['macro']
                if mudou:
                    try:
                        ok=avaliar(a,d['barras'],d['dias'],d['indice'],dict(ctx,macro=d.get('macro',0),agora=t,custo_lado=C))['apto']
                    except Exception:
                        ok=False
                    if not ok: raz='confirmação perdida'
                if not d.get('dias') or not d.get('barras'): raz='confirmação perdida'
            if p>=plano['gatilho'] and not raz:
                n=tamanho(s,a,p,plano['stop'])
                if not n: raz='capital'
                else:
                    gasto=p*n*(1+C)
                    s['caixa']=max(0,s['caixa']-gasto)
                    x=s['planos'].pop(a)
                    x.update(qtd=n,gasto=gasto,entrada=p,abertura=t,distancia=p-x['stop'])
                    s['pos'][a]=x
                    emitir('ENTRADA',x,'gatilho confirmado')
                    linha.update(status='ENTRADA',apto=True,motivo='gatilho confirmado')
            if raz:
                cancelar(raz)
                linha.update(status='CANCELADO',motivo=raz)
            continue
        try:
            q=avaliar(a,d['barras'],d['dias'],d['indice'],dict(ctx,macro=d.get('macro',0),agora=t,custo_lado=C))
            linha.update({k:q[k] for k in ('estrategia','regime','motivo','apto')})
        except Exception as exc:
            m['falhas']+=1
            linha.update(status='BLOQUEADO',motivo='dados técnicos '+type(exc).__name__)
            continue
        if not q['apto']:
            if risco>=2 or 'Cenário adverso' in q['motivo'] or 'custos' in q['motivo']:
                linha.update(status='BLOQUEADO')
            continue
        g,st,al=(q.get(k) for k in ('gatilho','stop','alvo'))
        raz=''
        if pausa: raz='pausa'
        elif risco>=2: raz='risco'
        elif not all(valido(i) for i in (g,st,al)) or not st<p<g<al: raz='gatilho já ultrapassado ou inválido'
        elif limites(g,st,al)<g: raz='relação ganho/risco'
        elif t<s['descanso'].get(a,0): raz='intervalo após saída'
        elif len(s['planos'])+len(s['pos'])>=3 or not tamanho(s,a,limites(g,st,al),st): raz='capital ou limite'
        elif not cr and not sessao(local(t+1500)): raz='fim do pregão'
        if raz:
            linha.update(status='BLOQUEADO',motivo=raz)
            continue
        validade=t+(14400 if cr else 3600)
        if not cr:
            for _ in range(61):
                if sessao(local(validade-1)): break
                validade-=60
            if validade<=t: continue
        plano=dict(ativo=a,estrategia=q['estrategia'],regime=q['regime'],gatilho=g,stop=st,
                   alvo=al,risco=risco,macro=d.get('macro',0),limite=limites(g,st,al),validade=validade,hora=t)
        s['planos'][a]=plano
        emitir('PLANO',plano,q['motivo'])
        linha['status']='PLANO'
    m['bloqueios']=sum(o['status']=='BLOQUEADO' for o in obs)
    checar(s)
    return eventos,obs,m
