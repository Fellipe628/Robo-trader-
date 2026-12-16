"""Pesquisa observacional, exclusivamente simulação. Pesos experimentais."""
import numpy as np
import pandas as pd

def indicadores(df):
    d=df.copy(); c=d.close; h=d.high; l=d.low; v=d.volume
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14).mean(); up=h.diff(); down=-l.diff()
    plus=100*up.where((up>down)&(up>0),0).rolling(14).mean()/atr
    minus=100*down.where((down>up)&(down>0),0).rolling(14).mean()/atr
    d['ADX']=(100*(plus-minus).abs()/(plus+minus).replace(0,np.nan)).rolling(14).mean()
    d['ATR']=atr; d['SMA21']=c.rolling(21).mean(); d['SMA50']=c.rolling(50).mean()
    d['RVOL']=v/v.shift().rolling(20).mean().replace(0,np.nan)
    d['OBV']=(np.sign(c.diff()).fillna(0)*v).cumsum()
    d['SUP']=l.shift().rolling(20).min(); d['RES']=h.shift().rolling(20).max()
    d['VWMA20']=(c*v).rolling(20).sum()/v.rolling(20).sum().replace(0,np.nan)
    return d

def avaliar(df, macro=0, lstm=None, mtf=0):
    if df is None or len(df)<61: return None
    # Última barra pode estar em formação; indicadores somente até a anterior.
    d=indicadores(df.iloc[:-1]); r=d.iloc[-1]; p=float(df.close.iloc[-1]); a=float(r.ATR)
    if not np.isfinite([p,a,r.SMA21,r.SMA50,r.SUP,r.RES,r.RVOL,r.ADX,r.VWMA20]).all() or min(p,a,r.SUP)<=0: return None
    alta=r.SMA21>r.SMA50 and r.close>r.SMA50
    volume=r.RVOL>=1.2 and r.OBV>d.OBV.iloc[-6]
    forte=r.ADX>=20; estrutura=r.close>r.VWMA20
    estrategias={'tendencia':bool(alta and forte),'rompimento':bool(r.close>r.RES and volume),'pullback':bool(alta and abs(r.close-r.SMA21)<=a and r.close>r.open),'reversao':bool(r.low<=r.SUP+a*.25 and r.close>r.open and r.close>d.close.iloc[-2] and volume)}
    gatilho=max(float(r.high),p)+.1*a; stop=min(float(r.low),gatilho-1.5*a); alvo=gatilho+2.5*(gatilho-stop)
    if stop<=0 or (gatilho-stop)/gatilho>.12: return None
    custo=.003 # hipótese por ida e volta, não tarifa real
    rr=(alvo-gatilho-custo*gatilho)/(gatilho-stop+custo*gatilho)
    fatores={'tendencia':25 if alta and forte else 10 if alta else 0,'volume':20 if volume else 0,'estrutura':20 if estrutura and any(estrategias.values()) else 0,'risco':15 if rr>=2 else 0,'macro':10 if macro>0 else 5 if macro==0 else 0,'lstm':10 if lstm is not None and np.isfinite(lstm) and lstm>0 else 0}
    return dict(qualidade=sum(fatores.values()),gatilho=gatilho,stop=stop,alvo=alvo,rr=rr,estrategias=estrategias,fatores=fatores,adx=float(r.ADX),rvol=float(r.RVOL),mtf=mtf)

def auditar(df):
    d=df.copy(); datas=pd.to_datetime(d.get('DataHora_UTC',d.DataHora),utc=True,errors='coerce').fillna(pd.to_datetime(d.DataHora,utc=True,errors='coerce')); d['DataHora_UTC']=datas.dt.strftime('%Y-%m-%d %H:%M:%S')
    p=pd.to_numeric(d.Preco,errors='coerce'); lstm=pd.to_numeric(d.get('LSTM_variacao',pd.Series(index=d.index,dtype=float)),errors='coerce')
    for h in (4,24):
        cols=[f'Preco_apos_{h}h',f'Retorno_{h}h_pct',f'Acerto_direcional_{h}h',f'LSTM_acerto_{h}h',f'Atraso_{h}h_min']
        for col in cols:d[col]=np.nan
        for _,g in d.assign(_t=datas,_p=p).dropna(subset=['_t','_p']).query('_p > 0').groupby('Ativo'):
            g=g.sort_values('_t'); ts=g._t.astype('datetime64[ns, UTC]').astype('int64').to_numpy(); prices=g._p.to_numpy(); ids=g.index.to_numpy(); targets=ts+h*3600*10**9; js=np.searchsorted(ts,targets)
            for k,j in enumerate(js):
                if j>=len(ts):continue
                atraso=(ts[j]-targets[k])/60e9
                if atraso>60:continue
                i=ids[k]; ret=(prices[j]/prices[k]-1)*100; s=str(d.at[i,'Veredito']).upper(); direcao=1 if 'COMPR' in s else -1 if 'VEND' in s else 0
                d.loc[i,cols[:3]]=[prices[j],ret,float(ret*direcao>0) if direcao else np.nan]; d.at[i,cols[4]]=atraso
                if pd.notna(lstm.loc[i]) and lstm.loc[i]!=0:d.at[i,cols[3]]=float(ret*lstm.loc[i]>0)
    return d
