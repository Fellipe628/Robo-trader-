import json
import os
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime,timezone
from pathlib import Path
import motor18 as m
import robo18 as r

def unix(text):
    return int(datetime.fromisoformat(text+'-03:00').timestamp())

T=unix('2026-12-21T11:00:00')
A='B3SA3'
def sinal(*args):
    return dict(estrategia='alta gradual',regime='alta',apto=True,motivo='teste',gatilho=61,stop=59,alvo=66)

def dados(p,t):
    return {A:dict(preco=p,timestamp=t,barras=[{}],dias=[{}],indice=[])}

class Teste(unittest.TestCase):
    def setUp(self):
        self.s=m.inicial(T)
    def passo(self,preco,t,ct=None,risco=0,pausa=False):
        eventos,obs,met=m.ciclo(self.s,t,dados(preco,ct if ct is not None else t),
            {A:{'risco':risco}},True,sinal,pausa)
        self.s['outbox'].extend(eventos)
        json.dumps(self.s,allow_nan=False)
        return eventos
    def entrar(self):
        self.assertEqual(self.passo(60,T)[0]['tipo'],'PLANO')
        return self.passo(61,T+900)[0]
    def test_gap_stop(self):
        e=self.entrar()
        self.assertIn(A,r.mensagens18.evento(e))
        self.assertEqual(e['tipo'],'ENTRADA')
        self.assertGreaterEqual(e['qtd'],1)
        f=self.passo(55,T+3700,risco=2,pausa=True)[0]
        self.assertTrue(f['gap'])
        self.assertEqual(f['preco'],55)
        self.assertAlmostEqual(self.s['caixa'],500+e['qtd']*(55*.9985-61*1.0015))
        enviados=[]
        self.assertTrue(r.despachar(self.s,T+3700,lambda x: enviados.append(x) or True))
        self.assertEqual(len(enviados),1)
        self.assertIn('VENDA',enviados[0])
    def test_confirmacao_atrasada(self):
        self.passo(60,T,T-900)
        self.assertFalse(self.passo(61,T+900,T))
        self.assertEqual(self.passo(61,T+1800,T+900)[0]['tipo'],'ENTRADA')
    def test_expira(self):
        self.passo(60,T)
        self.assertEqual(self.passo(61,T+3600)[0]['tipo'],'CANCELADO')
    def test_stale(self):
        self.assertFalse(self.passo(60,T,T-86400))
        self.assertFalse(self.passo(60,T,T+1))
        self.entrar()
        self.assertEqual(self.passo(58,T+1800,T+900)[0]['tipo'],'FALHA')
        self.assertIn(A,self.s['pos'])
    def test_ajuste(self):
        self.entrar()
        e=self.passo(64,T+1800)[0]
        self.assertEqual(e['tipo'],'STOP')
        self.assertGreater(e['stop'],61)
        self.assertEqual(self.passo(67,T+2700)[0]['motivo'],'alvo')
    def test_risco(self):
        self.passo(60,T)
        self.assertEqual(self.passo(61,T+900,risco=2)[0]['motivo'],'risco')
    def test_abertura(self):
        self.entrar()
        self.assertFalse(self.passo(58,T+86400)[0]['gap'])
    def test_reenvio(self):
        self.entrar()
        self.assertFalse(r.despachar(self.s,T+900,lambda x:False))
        self.assertEqual(len(self.s['outbox']),1)
        self.assertTrue(r.despachar(self.s,T+900,lambda x:True))
        self.assertFalse(self.s['outbox'])
    def test_relatorios(self):
        s=m.inicial(unix('2026-12-24T11:00:00'))
        with tempfile.TemporaryDirectory() as folder,patch.object(r,'RAIZ',Path(folder)):
            r.periodos(s,unix('2026-12-31T23:59:59'))
            self.assertEqual(len(s['outbox']),1)
            for i in range(2): r.periodos(s,unix('2027-01-04T09:30:00'))
            self.assertEqual(len(s['outbox']),3)
            self.assertEqual(sum('MENSAL' in e['texto'] for e in s['outbox']),1)
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(r,'RAIZ',Path(folder)),patch.object(r,'EST',Path(folder)/'estado.json'),patch.object(r.radar18,'atualizar',return_value={}),patch.object(r.dados18,'coletar',return_value={}),patch.dict(os.environ,dict(TELEGRAM_TOKEN='fake',TELEGRAM_CHAT_ID='fake',IMPORTAR_B3='NAO')):
            self.assertEqual(r.executar('diagnostico'),2)
            self.assertFalse(r.EST.exists())
            self.assertEqual(r.executar('simular'),2)
            self.assertTrue(r.EST.exists())
            self.assertTrue(list(r.RAIZ.glob('ciclos*')))
    def test_risco_moderado(self):
        self.passo(60,T)
        e=m.ciclo(self.s,T+900,dados(61,T+900),{A:{'risco':1}},True,lambda *a:dict(apto=False))[0]
        self.assertEqual(e[0]['tipo'],'CANCELADO')
    def test_replay_sem_futuro(self):
        import replay18
        bs=[dict(t=T+i*900,c=p) for i,p in enumerate([60,61,66])]
        def observar(a,b,d,ref,ctx):
            self.assertLessEqual(b[-1]['t']+900,ctx['agora'])
            self.assertEqual(d[-1]['t'],T-86400)
            self.assertTrue(all(k['t']+900<=ctx['agora'] for k in ref))
            return sinal()
        e,_,p=replay18.reproduzir({A:bs},{A:[dict(t=T-86400),dict(t=T)]},{'IBOV':bs},15,observar)
        self.assertEqual([x['tipo'] for x in e],['PLANO','ENTRADA','SAIDA'])
        self.assertFalse(p)
    def test_integrado(self):
        from test_sinais18 import amostra
        a,b,d,i,ctx=amostra()
        t=unix('2026-12-21T16:45:15')
        delta=t-ctx['agora']+3600
        for x in b+d+i: x['t']+=delta
        b=b[:-4]
        i=i[:-4]
        s=m.inicial(t)
        dados={a:dict(barras=b,dias=d,indice=i,preco=b[-1]['c'],timestamp=t)}
        ev,o,_=m.ciclo(s,t,dados,{a:{'risco':0}},True,r.sinais18.avaliar)
        self.assertEqual(o[0]['status'],'PLANO',o)
        self.assertIn('AGUARDE',r.mensagens18.evento(ev[0]))
    def test_relatorio_do_ciclo(self):
        self.entrar()
        self.passo(58,T+1800)
        with tempfile.TemporaryDirectory() as folder,patch.object(r,'RAIZ',Path(folder)):
            r.anexar('eventos',self.s['outbox'],T)
            r.periodos(self.s,T+7*86400)
            texto=self.s['outbox'][-1]['texto']
            for x in ['Alta gradual • 0/1','abaixo do stop','Stop 1',A]:
                self.assertIn(x,texto)
    def test_b3_sem_dados(self):
        _,_,met=m.ciclo(self.s,T,{'BTC':dict(preco=100,timestamp=T)}, {},True,sinal)
        self.assertEqual((met['b3'],met['b3_validos'],met['validos']),(1,0,1))
