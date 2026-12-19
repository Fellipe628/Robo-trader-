import unittest
from datetime import datetime
import replay18 as r
import motor18 as m

T=int(datetime(2026,12,16,11,0,tzinfo=m.BR).timestamp())
def sinal(*args):
    return dict(estrategia='retomada',regime='alta',apto=True,motivo='teste',gatilho=61,stop=59,alvo=66,percentil_atr=.2)

def exemplo(precos,passo):
    b=[dict(t=T+i*900-900,c=p) for i,p in enumerate(precos)]
    return r.executar({'PETR4':b},{'PETR4':[dict(t=T-86400)]},{},passo,sinal)

class TestReplay(unittest.TestCase):
    def test_misto(self):
        precos=[60,60,61,58,66]
        lento=exemplo(precos,30)
        misto=exemplo(precos,'misto')
        self.assertEqual(misto['cont']['ENTRADA'],1)
        self.assertEqual(misto['eventos'][1]['hora'],lento['eventos'][1]['hora'])
        self.assertEqual(misto['eventos'][-1]['motivo'],'stop')
        self.assertEqual(lento['eventos'][-1]['motivo'],'alvo')
        self.assertLess(misto['total'],0)
        self.assertGreater(lento['total'],0)
    def test_entrada_intermediaria(self):
        for p in (30,'misto',15):
            self.assertEqual(exemplo([60,61,60],p)['cont']['ENTRADA'], int(p==15))
    def test_abertas(self):
        a=exemplo([60,60,61,62],30)
        self.assertAlmostEqual(a['total'],a['pos']['PETR4']['qtd']*(62*(1-m.C)-61*(1+m.C)))
        self.assertEqual(a['baixa']['ENTRADA'],1)
        self.assertEqual(a['cont']['SAIDA'],0)
    def test_grade(self):
        for dia,n in [(16,24),(19,12)]:
            t=int(datetime(2026,12,dia,tzinfo=m.BR).timestamp())
            self.assertEqual(sum(r.grade(t+i*900) for i in range(96)),n)
            self.assertEqual(sum(r.grade(t+i*900,True) for i in range(96)),40 if dia==16 else 12)
