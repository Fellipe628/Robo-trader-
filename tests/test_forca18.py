import unittest
import replay18 as r

class Forca(unittest.TestCase):
    def test_preserva(self):
        q=dict(apto=True,relativa=.0009,stop=10)
        self.assertFalse(r.filtrar_forca('PETR4',q)['apto'])
        self.assertTrue(q['apto'])
        self.assertEqual(r.filtrar_forca('BTC',q),q)
    def test_sem_indice(self):
        for v in (None,float('nan'),-.01,0.):
            self.assertFalse(r.filtrar_forca('ITUB4',dict(apto=True,relativa=v))['apto'])
    def test_limite(self):
        for apto in [True,False]:
            q=dict(apto=apto,relativa=.001,stop=20,alvo=22)
            self.assertEqual(r.filtrar_forca('VALE3',q),q)
    def test_corte(self):
        t=r.CORTE
        a,b=r.separar([(t-900,t+900)])
        self.assertEqual(a[1],[(t-900,t)])
        self.assertEqual(b[1],[(t,t+900)])
