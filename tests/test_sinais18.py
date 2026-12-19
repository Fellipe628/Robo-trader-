import json
import unittest
from sinais18 import avaliar


def amostra():
    def barra(t, c, faixa, v=100):
        return dict(t=t, o=c-.04, h=c+faixa, l=c-faixa, c=c, v=v)

    hoje = 20000 * 86400
    dias = [barra(hoje - n*86400 + 46800, 100-.05*n, 1.5 if n <= 14 else 2.3)
            for n in range(60, 0, -1)]
    barras = [barra(hoje - n*86400 + 46800 + j*900, 100+.05*(j-31*n), .16)
              for n in range(5, -1, -1) for j in range(31)]
    referencia = [dict(b, c=100) for b in barras]
    ctx = dict(agora=barras[-1]["t"] + 915, risco=0, disponivel=True, macro=0)
    return ["PETR4", barras, dias, referencia, ctx]


class TestSinais(unittest.TestCase):
    def test_baixa_volatilidade(self):
        a = amostra()
        r = avaliar(*a)
        self.assertTrue(r["apto"], r)
        self.assertEqual(r["estrategia"], "alta gradual")
        self.assertTrue(r["stop"] < a[1][-1]["c"] < r["gatilho"] < r["alvo"])
        self.assertGreaterEqual(r["rr"], 1.15)
        self.assertEqual((r["m15"], r["h1"], r["d1"]), (1, 1, 1))
        json.dumps(r, allow_nan=False)

    def test_macro_nao_e_veto(self):
        a = amostra()
        a[-1].update(macro=-1, risco=1)
        self.assertTrue(avaliar(*a)["apto"])
        a[-1].update(risco=2)
        self.assertFalse(avaliar(*a)["apto"])

    def test_indice_fora_de_sincronia(self):
        a = amostra()
        a[3].pop(-2)
        self.assertIsNone(avaliar(*a)["relativa"])
        a[-1].update(macro=-1)
        self.assertFalse(avaliar(*a)["apto"])

    def test_custos(self):
        a = amostra()
        a[-1].update(custo_lado=.009)
        self.assertLess(avaliar(*a)["rr"], 1.15)
        self.assertFalse(avaliar(*a)["apto"])

    def test_nao_usa_futuro(self):
        a = amostra()
        anterior = avaliar(*a)
        a[1].append(dict(a[1][-1], t=a[1][-1]["t"]+900, c=300, h=305))
        a[2].append(dict(a[2][-1], t=a[2][-1]["t"]+86400, c=300, h=310))
        self.assertEqual(anterior, avaliar(*a))

    def test_volume_por_horario(self):
        a = amostra()
        a[1][-2]["v"] *= 100
        self.assertEqual(avaliar(*a)["rvol"], 1)
        a[1][-1]["v"] = 10
        self.assertFalse(avaliar(*a)["apto"])

    def test_cripto_sem_volume(self):
        a = amostra()
        for b in a[1]:
            b["v"] = 0
        self.assertFalse(avaliar(*a)["apto"])
        a[0] = "BTC"
        a[-1]["disponivel"] = False
        r = avaliar(*a)
        self.assertTrue(r["apto"], r)
        self.assertIsNone(r["vwap"])
        self.assertIsNone(r["relativa"])
        self.assertIn("radar indisponível", r["motivo"])

    def test_dados_ruins(self):
        for chave, valor in (("c", float("nan")), ("t", 2), ("v", -10), ("l", 200)):
            a = amostra()
            a[1][-1][chave] = valor
            self.assertFalse(avaliar(*a)["apto"])
        a = amostra()
        a[1].pop(-3)
        self.assertFalse(avaliar(*a)["apto"])

    def test_barra_antiga(self):
        for atraso in (2200, 7200, 86400):
            a = amostra()
            a[-1]["agora"] += atraso
            self.assertFalse(avaliar(*a)["apto"])

    def test_aguarda_inicio(self):
        a = amostra()
        a[1] = a[1][:-29]
        a[-1]["agora"] = a[1][-1]["t"]+905
        self.assertFalse(avaliar(*a)["apto"])
