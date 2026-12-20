import unittest
from datetime import datetime
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
import replay18 as r

F=int(datetime(2026,12,20,6,45,tzinfo=r.motor.BR).timestamp())
I=F-30*86400
T=int(datetime(2026,12,16,10,tzinfo=r.motor.BR).timestamp())
def barra(t,c=60):
    return dict(t=t,c=c,o=c,h=c+1,l=c-1,v=100)

def bolsa():
    grade=list(r._esperadas(I,F,True))
    return [barra(t) for t in grade if r.motor.local(t).hour<17 or t==grade[-3]]

class Blocos(unittest.TestCase):
    def test_b3_561(self):
        bs={'PETR4':bolsa(),'IBOV':bolsa()}
        self.assertEqual(len(bs['IBOV']),561)
        self.assertIsNone(r.janela_continua(bs,I,F,False))
        faixas=r.blocos(bs,I,F,False)
        self.assertEqual(len(faixas),19)
        self.assertEqual(sum((y-x)//900 for x,y in faixas),533)

    def test_lacunas(self):
        bs={'BTC':[barra(I+i*900) for i in range(100) if i!=50],
            'ETH':[barra(I+i*900) for i in range(100) if i!=60]}
        self.assertEqual(r.blocos(bs,I,I+90000,False),
            [(I,I+50*900),(I+51*900,I+60*900),(I+61*900,I+100*900)])
        self.assertFalse(r.blocos({'BTC':bs['BTC'][:31]},I,F,False))

    def test_posicao_e_historico(self):
        dados=[barra(T+i*900,p) for i,p in enumerate([60,61,62,60,58,57])]
        del dados[3]
        vistos=[]
        def sinal(a,b,*args):
            vistos.append([x['t'] for x in b])
            return dict(estrategia='retomada',regime='alta',apto=True,motivo='teste',
                        gatilho=61,stop=59,alvo=66,percentil_atr=.2)
        r1=r.simular_blocos({'PETR4':dados},{'PETR4':[barra(T-86400)]},[(T,T+2700),(T+3600,T+5400)],15,{},sinal)
        self.assertEqual(len(r1['abertas']),1)
        self.assertEqual(r1['cont']['SAIDA'],0)
        self.assertEqual(vistos[0],[T])
        self.assertIn([T,T+900,T+1800,T+3600],vistos)
        self.assertGreater(r1['por_bloco'][0],0)
        self.assertGreater(r1['total'],0)

    def test_integracao(self):
        class Relogio(datetime):
            @classmethod
            def now(cls,tz): return cls.fromtimestamp(F,tz)
        def cripto(v,f):
            n=2522 if v=='BTC-BRL' else 2221
            return [barra(f-i*900) for i in range(n,0,-1)]
        def barras(item,f,b,diario=False):
            return [barra(I-i*86400) for i in range(40,0,-1)] if diario else bolsa()
        log=StringIO()
        with patch.object(r,'datetime',Relogio),patch.object(r.dados18,'_lote',return_value={}),patch.object(r,'_mes_mb',cripto),patch.object(r.dados18,'_barras',barras),redirect_stdout(log):
            r.main()
        for s in ('561/620','2522/2880','2221/2880','B3 30','Cripto 15','Conjunta agenda30','Conjunta agenda15'):
            self.assertIn(s,log.getvalue())
