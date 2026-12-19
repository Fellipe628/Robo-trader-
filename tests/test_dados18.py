import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock
import dados18 as d


def hora(s="2026-12-16 11:37"):
    return datetime.fromisoformat(s).replace(tzinfo=d.BRT).astimezone(d.UTC)


def item(now, symbol="PETR4.SA", intervalo="15m", atraso=0):
    t = int(now.timestamp()) - atraso
    if intervalo == "15m":
        ts = [t//900*900 + i*900 for i in range(-5, 2)]
    else:
        ts = [t - 86400, t]
    return {"meta": {"regularMarketTime": t, "regularMarketPrice": 10,
                     "currency": "BRL", "symbol": symbol, "dataGranularity": intervalo,
                     "chartPreviousClose": 9.8},
            "timestamp": ts, "indicators": {"quote": [{
            k: [v]*len(ts) for k,v in dict(open=10, close=10, low=9, high=11, volume=21).items()}]}}


class TestDados(unittest.TestCase):
    def test_calendario(self):
        for dia in ("2026-11-20", "2026-12-24", "2026-12-31", "2027-02-08",
                    "2027-02-09", "2027-05-27", "2027-11-15", "2028-01-03", "2026-12-19"):
            self.assertFalse(d.sessao(hora(dia + " 12:22")), dia)
        for dia in ("2026-02-18", "2027-02-10"):
            self.assertFalse(d.sessao(hora(dia+" 12:59")))
            self.assertTrue(d.sessao(hora(dia+" 13:00")))
        for dt in ("2026-12-16 09:59", "2026-11-03 17:55", "2026-03-09 16:55",
                   "2027-06-01 17:00"):
            self.assertFalse(d.sessao(hora(dt)))
        for dt in ("2026-11-03 17:54", "2026-07-09 10:00", "2027-01-25 10:00"):
            self.assertTrue(d.sessao(hora(dt)))
        self.assertFalse(d.sessao(datetime(2026,12,16,12)))
        with self.assertRaises(ValueError):
            d.coletar({}, datetime(2026,12,16,12), ["BTC"])

    def test_feriado_sem_requisicao(self):
        with patch.object(d, "_lote") as m:
            self.assertIsNone(d.coletar({}, hora("2026-11-20 13:00"), ["WEGE3"])["WEGE3"]["preco"])
            m.assert_not_called()

    def test_precos_invalidos(self):
        n = hora()
        for atraso in (1201, -1):
            self.assertIsNone(d._cotacao(item(n, atraso=atraso), int(n.timestamp()))[0])
        x = item(n)
        for valor in (0, -1, "NaN", float("inf"), None):
            x["meta"]["regularMarketPrice"] = valor
            self.assertIsNone(d._cotacao(x, int(n.timestamp()))[0])

    def test_validacao_da_resposta(self):
        for campo, valor in [("currency","USD"), ("symbol","ABEV3.SA"), ("dataGranularity","5m")]:
            x = item(hora())
            x["meta"][campo] = valor
            mock = MagicMock()
            mock.return_value.__enter__.return_value.read.return_value = json.dumps({"chart": {"result":[x]}})
            with patch.object(d, "urlopen", mock), self.assertRaises(ValueError):
                d._baixar("PETR4.SA", "15m", "1mo")

    def test_candles_cache_cambio(self):
        n = hora()
        state = {}
        with patch.object(d, "_baixar", side_effect=lambda s,i,p: item(n,s,i,900)) as m:
            res = d.coletar(state,n,["PETR4","ETH","BTC"])
            self.assertEqual(res["PETR4"]["preco"], 10)
            for r in res.values():
                self.assertEqual(len(r["dias"]), 1)
                self.assertEqual(len(r["barras"]), 5)
                self.assertLessEqual(r["barras"][-1]["t"]+900, r["timestamp"])
                self.assertTrue(-1 <= r["macro"] <= 1)
            self.assertEqual(len(res["ETH"]["indice"]), 5)
            self.assertEqual(res["BTC"]["indice"], [])
            self.assertIn(("BTC-BRL","15m","5d"), [o.args for o in m.call_args_list])
            m.reset_mock()
            d.coletar(json.loads(json.dumps(state)), n, ["PETR4","ETH","BTC"])
            self.assertNotIn("1d", [o.args[1] for o in m.call_args_list])
        with patch.object(d,"_lote",return_value={}):
            self.assertIsNone(d.coletar(state,n,["PETR4"])["PETR4"]["preco"])

    def test_limite_http(self):
        n = hora()
        estado = {}
        with patch.object(d, "_lote", return_value={"limite":True}) as m:
            d.coletar(estado,n,["BTC"])
            self.assertIn("429", d.coletar(estado,n+timedelta(minutes=15),["BTC"])["BTC"]["erro"])
            self.assertEqual(m.call_count,1)
            d.coletar(estado,n+timedelta(minutes=30),["BTC"])
            self.assertEqual(m.call_count,2)

    def test_ohlc(self):
        n = hora()
        x = item(n)
        x["indicators"]["quote"][0]["high"][0] = 8
        x["indicators"]["quote"][0]["low"][1] = None
        self.assertEqual(len(d._barras(x, int(n.timestamp()), True)), 3)

    def test_cripto_fim_semana(self):
        n = hora("2026-12-19 17:00")
        with patch.object(d, "_baixar", side_effect=lambda s,i,p:item(n,s,i)) as m:
            r = d.coletar({},n,["PETR4","BTC"])
            self.assertFalse(any(c.args[0].endswith(".SA") for c in m.call_args_list))
            self.assertEqual(r["BTC"]["preco"],10)
            self.assertIsNone(r["PETR4"]["preco"])

if __name__ == "__main__":
    unittest.main()
