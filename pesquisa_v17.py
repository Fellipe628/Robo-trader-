"""Experimento prospectivo: preços observados, não execução real nem backtest."""
import json, os, math
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from inteligencia_v16 import avaliar
STATE=Path('estado_v17.json'); LOG=Path('eventos_v17.jsonl')
COST=.0015

def save(state):
    tmp=STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(state,allow_nan=False,indent=2)); tmp.replace(STATE)

def event(now, key, status, **kw):
    with LOG.open('a',encoding='utf8') as f: f.write(json.dumps(dict(hora=now.isoformat(),chave=key,status=status,**kw),allow_nan=False)+'\n')

def step(state, key, now, p, candidate, eligible, stock=False):
    """One independent R$500 virtual sleeve per strategy, max 3 x R$50."""
    strategy=key.split(':')[0]; book=state.setdefault('books',{}).setdefault(strategy,{'cash':500.,'closed':0,'wins':0,'net':0.})
    plans=state.setdefault('plans',{}); old=plans.get(key)
    if old:
        age=(now-datetime.fromisoformat(old['hora'])).total_seconds()/3600
        if old['status']=='OPEN':
            if p<=old['stop'] or p>=old['alvo'] or age>=168:
                proceeds=p*old['qty']*(1-COST); net=proceeds-old['spent']; book['cash']+=proceeds; book['closed']+=1; book['wins']+=int(net>0); book['net']+=net
                del plans[key]; return 'EXIT',dict(old,saida=p,liquido=net,motivo='stop' if p<=old['stop'] else 'alvo' if p>=old['alvo'] else 'prazo')
            return 'HOLD',old
        if age>=24 or p<=old['stop'] or p>old['gatilho']+.25*(old['gatilho']-old['stop']):
            del plans[key]; return 'CANCEL',dict(old,preco=p,motivo='prazo/stop/atraso')
        if eligible and candidate and p>=old['gatilho']:
            count=sum(v['status']=='OPEN' and k.startswith(strategy+':') for k,v in plans.items())
            budget=min(50.,book['cash']); qty=budget/(p*(1+COST)); qty=math.floor(qty) if stock else qty
            if count>=3 or qty<=0: return 'BLOCK',dict(old,motivo='capital/limite')
            spent=qty*p*(1+COST); book['cash']-=spent; old.update(status='OPEN',hora=now.isoformat(),entrada=p,qty=qty,spent=spent); return 'ENTRY',old
        return 'WAIT',old
    if eligible and candidate:
        plans[key]=dict(candidate,status='PLAN',hora=now.isoformat()); return 'PLAN',plans[key]
    return 'NONE',{'motivo':'sem condição técnica ou dados válidos'}

def run(tabela, dfs, dentro, crypto, send, paused):
    now=datetime.now(timezone.utc); state=json.loads(STATE.read_text()) if STATE.exists() else {}
    previous=state.get('last'); gap=(now-datetime.fromisoformat(previous)).total_seconds()/60 if previous else 0
    print(f'V17 intervalo desde pesquisa anterior: {gap:.1f} min')
    if gap>90 and not paused: send(f'⚠️ V17: intervalo de {gap/60:.1f}h entre pesquisas. Não houve monitoramento contínuo.')
    state['last']=now.isoformat(); count=0
    for _,r in tabela.iterrows():
        a=r['Ativo']; df=dfs.get(a); stock=a not in crypto
        if stock and not dentro: continue
        if df is None or df.empty or pd.isna(r['Preço']): continue
        p=float(r['Preço']); stamp=pd.Timestamp(df.index[-1]); age=(pd.Timestamp(now)-stamp).total_seconds()/3600
        if not math.isfinite(p) or p<=0 or age<0 or age>(24 if stock else 5):
            event(now,a,'STALE',idade_h=age); continue
        q=avaliar(df,r.get('Macro_Score',0),r.get('LSTM_variacao'),r.get('MTF',0))
        flags=q['estrategias'].copy() if q else dict.fromkeys(['tendencia','rompimento','pullback','reversao'],False)
        flags['lstm']=bool(pd.notna(r.get('LSTM_variacao')) and r.get('LSTM_variacao')>0)
        flags['combinada']=bool(q and q['qualidade']>=75 and r.get('MTF',0)>0)
        for strategy,flag in flags.items():
            candidate={k:float(q[k]) for k in ('gatilho','stop','alvo')} if q and flag and q['rr']>=2 else None
            key=f'{strategy}:{a}'; status,details=step(state,key,now,p,candidate,not paused,stock)
            event(now,key,status,preco=p,**{k:v for k,v in details.items() if k not in ('preco','status','hora')}); count+=1
            if strategy=='combinada' and status in ('PLAN','ENTRY','EXIT','CANCEL') and not paused:
                send(f'V17 pesquisa SIMULADA — {a}: {status}\nPreço observado R$ {p:.2f}\nGatilho {details.get("gatilho",0):.2f} | Stop {details.get("stop",0):.2f} | Alvo {details.get("alvo",0):.2f}\nEstratégia combinada experimental; não é ordem.')
    day=(now-pd.Timedelta(hours=3)).date().isoformat()
    if state.get('report')!=day and (now-pd.Timedelta(hours=3)).hour>=20 and not paused:
        lines=['V17 — carteiras experimentais (R$500 cada)']+[f'{k}: {v["closed"]} encerradas, {v["wins"]} positivas, líquido R$ {v["net"]:.2f}' for k,v in state.get('books',{}).items()]
        if send('\n'.join(lines)): state['report']=day
    save(state); print(f'V17 pesquisa: {count} avaliações; B3 em janela={dentro}')
