import json
import contextlib, io
import unittest
from datetime import datetime, timezone
from urllib.error import HTTPError
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import dados18 as d

NOW = datetime(2026,12,19,22,48,tzinfo=timezone.utc)
T = int(NOW.timestamp())

def resposta(url,timeout):
    u=urlsplit(url.full_url)
    if u.hostname != 'api.mercadobitcoin.net':
        raise HTTPError(u.geturl(),404,'indisponivel',{},None)
    if u.path.endswith('/trades'):
        p='250000' if 'BTC-BRL' in u.path else '9000'
        x=[dict(price=p,date=T-10,tid=10),dict(price='1',date=T-15,tid=3)]
    else:
        q=parse_qs(u.query)
        n=int(q['countback'][0])
        janela=900 if q['resolution'][0]=='15m' else 86400
        fim=int(q['to'][0])//janela*janela
        x=dict(t=[fim-janela*i for i in range(n)],o=['10']*n,c=['11']*n,
               l=['9']*n,h=['12']*n,v=['1']*n)
    class Res:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,n): return json.dumps(x).encode()[:n]
    return Res()

class Mercado(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        for p in (patch.object(d.time,'time',return_value=T),patch.object(d.time,'sleep'),
                  patch.object(d,'_proxima_mb',0.),patch.object(d,'urlopen',side_effect=resposta)):
            self.addCleanup(p.stop)
            p.start()

    def test_coleta_sem_yahoo(self):
        r=d.coletar({},NOW,['BTC','ETH','PETR4'])
        self.assertEqual([r[a]['preco'] for a in ('BTC','ETH','PETR4')],[250000,9000,None])
        self.assertEqual(len(r['ETH']['indice']),479)
        self.assertEqual(len(r['BTC']['dias']),200)
        self.assertEqual(r['ETH']['timestamp'],T-10)
        self.assertLessEqual(r['BTC']['barras'][-1]['t']+900,T-10)

    def test_sem_preco_inventado(self):
        m=d._mercado('BTC-BRL','15m','5d')['meta']
        for pre,ts in [('nan',T),('0',T),('12',T+1),('12',T-1201)]:
            m['negocios']=[dict(price=pre,date=ts)]
            self.assertIsNone(d._preco_mb(m,T)[0])

    def test_moeda_e_tempo(self):
        m=d._mercado('ETH-BRL','15m','5d')['meta']
        for fator in [1,1000,1000000,1000000000]:
            m['negocios']=[dict(date=(T-1)*fator,price='9100')]
            self.assertEqual(d._preco_mb(m,T),(9100,T-1,''))
        m['currency']='USD'
        self.assertIsNone(d._preco_mb(m,T)[0])

    def test_pausa_independente(self):
        r=d.coletar({'yahoo_aguardar_ate':T+300},NOW,['BTC'])
        self.assertEqual(r['BTC']['preco'],250000)
        with patch.object(d,'_mb_get',side_effect=HTTPError('x',429,'limite',{},None)) as m:
            estado={}
            r=d.coletar(estado,NOW,['ETH','BTC'])
            self.assertEqual(m.call_count,1)
            self.assertEqual(estado['mb_aguardar_ate'],T+1800)
            self.assertNotIn('yahoo_aguardar_ate',estado)

    def test_replay(self):
        r=d._baixar('ETH-BRL','15m','1mo')
        self.assertEqual(len(r['timestamp']),2880)
        self.assertEqual(r['timestamp'],sorted(set(r['timestamp'])))

    def test_barras_truncadas(self):
        with patch.object(d,'_mb_get',return_value=dict(t=[T],o=[],h=[],l=[],c=[],v=[])):
            with self.assertRaises(ValueError):
                d._mercado('BTC-BRL','1d','1y')
