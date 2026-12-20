import unittest
from replay18 import medir

def serie(n=8):
    return {'BTC':[dict(t=i*900,c=100+i) for i in range(n)]}

def evento(tipo='ENTRADA'):
    return dict(ativo='BTC',hora=900,preco=100,tipo=tipo,estrategia='retomada',baixa_atr=True)

class Auditoria(unittest.TestCase):
    def test_custos(self):
        r=medir([evento()],serie())
        self.assertAlmostEqual(r['ENTRADA',30,'geral'][0],100*(102*.9985/(100*1.0015)-1))
        self.assertEqual(r['ENTRADA',60,'ATR baixo no plano'],r['ENTRADA',60,'retomada'])
        self.assertEqual(r['ENTRADA',120,'geral'],[None])
    def test_lacuna_interna(self):
        s=serie()
        del s['BTC'][1]
        self.assertEqual(medir([evento()],s)['ENTRADA',60,'geral'],[None])
    def test_plano(self):
        ev=[evento('PLANO'),dict(ativo='BTC',hora=1800,tipo='CANCELADO',motivo='prazo'),evento('PLANO'),evento(),evento('PLANO')]
        r=medir(ev,serie())
        for nome in ['cancelado por prazo','confirmado','pendente']:
            self.assertEqual(len(r['PLANO',60,nome]),1)
    def test_sem_preco_futuro(self):
        s=serie()
        v=medir([evento()],s)['ENTRADA',30,'geral']
        s['BTC'][3]['c']=500
        self.assertEqual(medir([evento()],s)['ENTRADA',30,'geral'],v)

    def test_confirmacao_tardia(self):
        ev=[evento('PLANO'),dict(evento(),hora=5400)]
        r=medir(ev,serie())
        self.assertEqual(len(r['PLANO',60,'pendente']),1)
        self.assertNotIn(('PLANO',60,'confirmado'),r)
