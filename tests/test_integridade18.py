import unittest
from unittest.mock import patch
from datetime import datetime
import replay18 as r
T=int(datetime(2026,12,14,10,tzinfo=r.motor.BR).timestamp())
def barras(i,j):
    return [{'t':T+900*n} for n in range(i,j)]

class Integridade(unittest.TestCase):
    def test_salto_de_24_dias(self):
        bs=barras(0,100)+barras(2400,2600)
        self.assertEqual(r.janela_continua({'ETH':bs},T,T+2600*900,False),(T+2400*900,T+2600*900))
    def test_falha_de_um_ativo(self):
        bs={'BTC':barras(0,100),'ETH':barras(0,60)+barras(61,100)}
        self.assertEqual(r.janela_continua(bs,T,T+90000,False),(T,T+60*900))
    def test_intervalo_noturno(self):
        fim=T+86400*2
        b=[{'t':t} for t in r._esperadas(T,fim,True)]
        self.assertEqual(len(b),62)
        self.assertEqual(r.janela_continua({'VALE3':b},T,fim,False),(T,b[-1]['t']+900))
    def test_sem_trecho(self):
        self.assertIsNone(r.janela_continua({'ETH':barras(0,28)+barras(50,80)},T,T+90000,False))
    def test_duplicada(self):
        with self.assertRaises(ValueError): r.janela_continua({'ETH':barras(0,40)*2},T,T+90000,False)
    def test_coleta_fixa(self):
        def resposta(caminho,**kw):
            ts=list(range(kw['from'],kw['to']+1,900))
            self.assertEqual(len(ts),480)
            return dict(t=ts,**{k:['10']*len(ts) for k in 'ohlcv'})
        with patch.object(r.dados18,'_mb_get',side_effect=resposta) as m:
            b=r._mes_mb('ETH-BRL',T)
            self.assertEqual(m.call_count,6)
            self.assertEqual(len(b),2880)
            self.assertEqual(b[0]['t'],T-30*86400)
            self.assertEqual(b[-1]['t'],T-900)
