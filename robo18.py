"""CLI local e GitHub Actions. Nenhuma conexão com corretoras."""
import argparse
import csv
import json
import os
import time
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.parse import urlencode
from urllib.error import HTTPError
import dados18, radar18, sinais18, mensagens18
from motor18 import ATIVOS, CRIPTO, C, inicial, ciclo, checar, local

RAIZ=Path('dados18')
EST=RAIZ/'estado.json'

def serial(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def salvar(s):
    checar(s)
    tmp=EST.with_suffix('.tmp')
    tmp.write_text(serial(s)+'\n',encoding='utf8')
    tmp.replace(EST)

def importar(s,arquivo):
    with open(arquivo,encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['Status']!='ABERTO': continue
            a=r['Ativo']
            if a in s['pos'] or a in CRIPTO or a not in ATIVOS: raise ValueError('Revise o legado B3')
            p,n,st,al=map(float,(r['Preco_Compra'],r['Qtd_Restante'],r['Stop_Atual'],r['Alvo']))
            if not n.is_integer() or al<=p: raise ValueError('Legado incompatível')
            gasto=p*n*(1+C)
            s['caixa']-=gasto
            s['pos'][a]=dict(ativo=a,estrategia='legado',regime='-',abertura=s['inicio'],
                 stop=st,alvo=al,entrada=p,qtd=n,gasto=gasto,distancia=max(abs(p-st),p*.01))
    checar(s)

def anexar(nome,linhas,t):
    if not linhas: return
    arq=RAIZ/f'{nome}-{local(t):%Y-%m}.jsonl'
    with arq.open('a',encoding='utf8') as f:
        for x in linhas: f.write(serial(x)+'\n')

def ler(nome,ini,fim):
    meses={ini.strftime('%Y-%m'),fim.strftime('%Y-%m')}
    for mes in sorted(meses):
        arq=RAIZ/f'{nome}-{mes}.jsonl'
        if arq.exists():
            with arq.open(encoding='utf8') as f:
                for linha in f:
                    x=json.loads(linha)
                    if ini<=local(x['hora']).date()<=fim: yield x

def periodos(s,t):
    hoje=local(t).date()
    primeiro=local(s['inicio']).date()
    for nome in ('Semanal','Mensal'):
        ini=date.fromisoformat(s.setdefault('proximos',{}).get(nome,
             str(primeiro-timedelta(days=primeiro.weekday()) if nome=='Semanal' else primeiro.replace(day=1))))
        while True:
            prox=ini+timedelta(days=7) if nome=='Semanal' else (ini+timedelta(days=32)).replace(day=1)
            if prox>hoje: break
            fim=prox-timedelta(days=1)
            ev=list(ler('eventos',ini,fim))
            met=list(ler('ciclos',ini,fim))
            m={k:sum(x.get(k,0) for x in met) for k in ('ciclos','falhas','bloqueios','lacunas','b3')}
            m['parcial']=local(s['inicio']).date()>=ini or len({local(x['hora']).date() for x in met})<(prox-ini).days
            texto=mensagens18.relatorio(nome,ini,fim,ev,list(s['pos'].values()),m)
            com_dados=sum(1 for x in met if x.get('b3_validos'))
            texto+=f"\nBolsa • {com_dados}/{m['b3']} ciclos no pregão com alguma ação válida. Abertas na geração do relatório."
            if not com_dados: texto+="\nSem cobertura B3 confirmada no período." 
            s['outbox'].append(dict(tipo='RELATORIO',id=f'{nome}-{ini}',texto=texto,hora=t))
            ini=prox
        s['proximos'][nome]=str(ini)

def envio(texto):
    token=os.getenv('TELEGRAM_TOKEN','').strip()
    chat=os.getenv('TELEGRAM_CHAT_ID','').strip()
    if not token or not chat: return False
    req=Request('https://api.telegram.org/bot'+token+'/sendMessage',
         data=urlencode(dict(chat_id=chat,text=texto,disable_web_page_preview='true')).encode())
    try:
        with urlopen(req,timeout=6) as r: return json.load(r).get('ok') is True
    except HTTPError as exc:
        print('Telegram HTTP',exc.code)
    except Exception as exc: print('Telegram indisponível',type(exc).__name__)
    return False

def despachar(s,t,enviar=envio):
    pend=[]
    # Uma posição já encerrada nunca deve gerar um aviso de compra pendente.
    for e in s['outbox']:
        tipo=e['tipo']
        a=e.get('ativo')
        pos=s['pos'].get(a,{})
        if tipo=='PLANO' and (t>=e['validade'] or s['planos'].get(a,{}).get('hora')!=e['hora']): continue
        if tipo in ('ENTRADA','STOP','FALHA') and pos.get('abertura')!=e['abertura']: continue
        if tipo=='STOP' and pos['stop']!=e['stop']: continue
        if tipo=='FALHA' and a not in s['avisos']: continue
        if tipo=='ENTRADA' and pos['stop']!=e['stop']: continue
        pend.append(e)
    pend.sort(key=lambda e:(e['tipo']=='RELATORIO',e['hora']))
    s['outbox']=pend
    for i in range(min(10,len(pend))):
        if i: time.sleep(1.1)
        e=pend[0]
        msg=e['texto'] if e['tipo']=='RELATORIO' else mensagens18.evento(e)
        if e['tipo']!='RELATORIO' and t-e['hora']>1200:
            msg='REGISTRO ATRASADO • Consulte o estado atual.\n'+msg
        if not enviar(msg+f"\nRef. {e['id']}"): return False
        pend.pop(0)
    return True

def executar(modo):
    if modo=='enviar':
        s=json.loads(EST.read_text(encoding='utf8'))
        ok=despachar(s,int(time.time()))
        salvar(s)
        print('Mensagens pendentes',len(s['outbox']))
        return 0 if ok else 1
    gravar=modo=='simular'
    if gravar and (not os.getenv('TELEGRAM_TOKEN') or not os.getenv('TELEGRAM_CHAT_ID')):
        raise RuntimeError('Configure os dois secrets do Telegram.')
    now=datetime.now(timezone.utc)
    if EST.exists():
        s=json.loads(EST.read_text(encoding='utf8'))
        checar(s)
    else:
        if any(RAIZ.glob('*.jsonl')): raise RuntimeError('Estado ausente com histórico existente')
        s=inicial(int(now.timestamp()))
        if os.getenv('IMPORTAR_B3')=='SIM': importar(s,'portfolio_v12.csv')
    try: ctx=radar18.atualizar(s,now,ATIVOS)
    except Exception as exc:
        print('Radar indisponível',type(exc).__name__)
        ctx={}
    agora=datetime.now(timezone.utc)
    try: dados=dados18.coletar(s,agora,ATIVOS)
    except Exception as exc:
        print('Coleta indisponível',type(exc).__name__)
        dados={}
    fim=datetime.now(timezone.utc)
    t=int(fim.timestamp())
    if t<=s.get('ultimo',0): raise ValueError('Relógio regressivo')
    if gravar: periodos(s,t)
    eventos,obs,m=ciclo(s,t,dados,ctx,dados18.sessao(fim),sinais18.avaliar,os.getenv('PAUSAR')=='SIM')
    s['ultimo']=t
    print('B3 aberta:',bool(m['b3']),'| Cotações válidas:',len(obs),'| Monitoradas:',list(s['pos']))
    print('Radar disponível para',sum(bool(v.get('disponivel')) for v in ctx.values()),'ativos.')
    for a,d in dados.items(): print(a,d.get('erro',''),d.get('aviso',''))
    for x in obs: print(x['ativo'],x['status'],x['motivo'])
    if gravar:
        RAIZ.mkdir(exist_ok=True)
        anexar('eventos',eventos,t)
        anexar('observacoes',obs,t)
        anexar('ciclos',[m],t)
        s['outbox'].extend(eventos)
        salvar(s)
    else:
        print('DIAGNÓSTICO • sem gravação, Telegram ou ordens.')
        for e in eventos: print(mensagens18.evento(e))
    if m['b3'] and not m['b3_validos']:
        print('B3 aberta sem cotações válidas de ações.')
        return 2
    return 0 if obs else 2

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('modo',choices=['diagnostico','simular','enviar'],nargs='?',default='diagnostico')
    raise SystemExit(executar(parser.parse_args().modo))
