import unittest
import replay18 as r

class Posterior(unittest.TestCase):
    def medir(self,ts,evento='CANCELADO',motivo='preço acima do limite'):
        bs={'BTC':[dict(t=i*900,c=p) for i,p in enumerate(ts) if p]}
        e=dict(ativo='BTC',tipo=evento,motivo=motivo,hora=1800,baixa_atr=True)
        return r.teste_posterior([e],bs,[('BTC',1800,'negado')])
    def test_alta_anterior(self):
        v=self.medir([80,100,99,98,102])
        self.assertLess(v['acima do limite',0,30][0],0)
        self.assertGreater(v['acima do limite',15,30][0],0)
        self.assertEqual(v['negado',0,30],v['acima do limite',0,30])
    def test_falta(self):
        v=self.medir([80,100,None,98,102])
        for espera in (0,15): self.assertEqual(v['acima do limite',espera,30],[None])
    def test_custo(self):
        v=self.medir([100]*10,'ENTRADA')
        self.assertAlmostEqual(v['entrada',0,120][0],100*(.9985/1.0015-1))
        self.assertEqual(v['entrada',15,120],[None])
    def test_prazo(self):
        v=self.medir([100]*10,motivo='prazo')
        self.assertEqual(v['prazo',0,30],v['ATR baixo no plano / prazo',0,30])
        self.assertNotIn(('entrada',0,30),v)
