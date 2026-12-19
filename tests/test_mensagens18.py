from datetime import date, datetime, timezone
import unittest
from mensagens18 import evento, relatorio


class Mensagens(unittest.TestCase):
    def setUp(self):
        self.hora = datetime(2026, 12, 21, 13, 6, tzinfo=timezone.utc).timestamp()
        self.dados = dict(ativo="ABEV3", estrategia="continuação", regime="tendência",
                          hora=self.hora, cotacao=self.hora-60, preco=15.65, entrada=16.10,
                          qtd=3, gatilho=16.10, limite=16.21, validade=self.hora+3600,
                          stop=15.80, alvo=17, motivo="stop", liquido=-1.49, retorno=-3.08)

    def test_plano(self):
        s = evento(dict(self.dados, tipo="PLANO"))
        for texto in ("AGUARDE", "16,10", "16,21", "21/12 11:06", "10:05", "Continuação"):
            self.assertIn(texto, s)

    def test_compra_fracionada(self):
        s = evento(dict(self.dados, tipo="ENTRADA", ativo="BTC", qtd=.000002, entrada=250000, stop=240000, alvo=270000))
        self.assertIn("0,000002 BTC", s)
        self.assertIn("R$ 0,50", s)
        self.assertIn("-4,00%", s)

    def test_prejuizo(self):
        s = evento(dict(self.dados, tipo="SAIDA", gap=True))
        for texto in ("VENDA SIMULADA", "−R$ 1,49", "R$ 0,15", "lacuna", "-3,08%"):
            self.assertIn(texto, s)

    def test_somente_sinais(self):
        with self.assertRaises(ValueError):
            evento({"tipo": "NOTICIA"})
        for tipo in ["ENTRADA", "PLANO", "SAIDA", "CANCELADO", "FALHA", "STOP"]:
            teste = "https://site/anuncio"
            s = evento(dict(self.dados, tipo=tipo, estrategia=teste, motivo=teste, noticia=teste, ativo=teste, regime=teste))
            self.assertNotIn(teste, s)
            self.assertIn("SIMULAÇÃO", s)

    def test_cancelamento(self):
        self.assertIn("teto", evento(dict(self.dados, tipo="CANCELADO", motivo="preço acima do limite")))
        self.assertIn("segue aberta", evento(dict(self.dados, tipo="STOP")))
        self.assertIn("cotação na corretora", evento(dict(self.dados, tipo="FALHA")))

    def test_relatorio(self):
        saidas = [dict(self.dados, tipo="SAIDA", liquido=i) for i in (12, 0, -6, None)]
        saidas += [dict(self.dados, tipo="SAIDA", ativo="ETH", liquido=-9)]
        s = relatorio("Mensal", date(2026,12,1), date(2026,12,31), saidas, [{"ativo":"ETH"}], {"ciclos":120, "lacunas":1})
        b3, cripto = s.split("CRIPTO")
        self.assertIn("33,3%", b3)
        self.assertIn("R$ 6,00", b3)
        self.assertIn("valor inválido", b3)
        self.assertIn("−R$ 9,00", cripto)
        self.assertIn("0,0%", cripto)
        self.assertIn("Abertas agora 1", cripto)
        self.assertLess(len(s.encode("utf-16-le"))//2, 3500)

    def test_sem_dados(self):
        s = relatorio("Semanal", date(2026,12,21), date(2026,12,27), [], [], {"parcial":True})
        self.assertIn("incompleto", s)
        self.assertIn("Sem encerramentos", s)
        self.assertNotIn("0,0%", s)
