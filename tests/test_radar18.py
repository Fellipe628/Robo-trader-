import json
import os
import time
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
import radar18 as radar

T = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
A = ["BTC", "ETH", "PETR4", "VALE3"]


class TestRadar(unittest.TestCase):
    def test_relevancia(self):
        for titulo in ("Bitcoin: promoção de cassino", "VALE3 apóia futebol", "Vale a pena conhecer o Rio?", "alta na temperatura"):
            for ativo in A:
                self.assertEqual(radar.classificar(titulo, ativo, True)[0], 0)
        self.assertEqual(radar.classificar("Guerra pressiona petróleo", "PETR4")[0], 1)
        self.assertEqual(radar.classificar("Guerra pressiona petróleo", "VALE3")[0], 0)
        self.assertEqual(radar.classificar("Copom divulga ata", "PETR4")[0], 1)
        self.assertEqual(radar.classificar("Copom divulga ata", "BTC")[0], 0)
        self.assertEqual(radar.classificar("Enchente afeta mineradora Vale", "VALE3")[0], 1)

    def test_gravidade(self):
        for titulo in ("Petrobras nega ataque cibernético", "Petrobras sofre ataque cibernético?", "Petrobras pode sofrer ataque cibernético"):
            self.assertLess(radar.classificar(titulo, "PETR4", True)[0], 2)
        self.assertEqual(radar.classificar("Petrobras sofre ataque cibernético", "PETR4", False)[0], 1)

    @patch.dict(os.environ, {"APITUBE_KEY": "nao_salvar"})
    @patch("radar18._consultar")
    def test_contexto(self, consultar):
        st = {}
        evento = "Petrobras sofre ataque cibernético no Brasil"
        dado = (evento, T.isoformat())
        consultar.return_value = {"economia": [dado, dado, ("Ataque cibernético ETH", "sem data")],
                                  "api_brasil": [dado], "cripto": [("ETH hacked", (T+timedelta(hours=1)).isoformat())]}
        radar.atualizar(st, T, ["BTC"])
        resultado = radar.atualizar(st, T, A)
        self.assertEqual(resultado["PETR4"]["risco"], 2)
        self.assertTrue(resultado["PETR4"]["disponivel"])
        self.assertFalse(resultado["ETH"]["disponivel"])
        self.assertEqual(resultado["ETH"]["risco"], 0)
        self.assertEqual(len(st["radar18"]["eventos"]), 1)
        for valor in ("nao_salvar", evento):
            self.assertNotIn(valor, json.dumps(st, ensure_ascii=False))
        consultar.return_value = {}
        for h, risco in [(0, 2), (5, 1), (24, 0)]:
            self.assertEqual(radar.atualizar(st, T+timedelta(hours=h), A)["PETR4"]["risco"], risco)

    @patch.dict(os.environ, {"APITUBE_KEY": "chave"})
    @patch("radar18._consultar", return_value={})
    def test_limites(self, consultar):
        st = {}
        for minuto in range(0, 1440, 5):
            radar.atualizar(st, T.replace(hour=0)+timedelta(minutes=minuto), A)
        self.assertEqual(sum(k.startswith("api_") for c in consultar.call_args_list for k in c.args[0]), 4)
        self.assertEqual(consultar.call_count, 48)

    @patch("radar18._baixar", side_effect=lambda *a: time.sleep(.25))
    def test_prazo(self, baixar):
        self.assertEqual(radar._consultar({"economia": ("teste", "")}, .025), {})

    def test_datas(self):
        self.assertIsNone(radar._data("2026-12-01T00:00:00"))
        self.assertEqual(radar._data("Thu, 10 Dec 2026 10:00:00 GMT"), T.timestamp())

    @patch("radar18.build_opener")
    def test_interpretacao(self, opener):
        ler = opener.return_value.open.return_value.__enter__.return_value.read
        ler.return_value = b'<rss><channel><item><title>Copom</title><pubDate>ontem</pubDate></item></channel></rss>'
        self.assertEqual(radar._baixar(radar.FONTES['economia'], ''), [('Copom', 'ontem')])
        ler.return_value = b'{"results":[{"title":"Fed","published_at":"2026-12-10T10:00:00Z"}]}'
        self.assertEqual(radar._baixar(radar.API+'bitcoin', 'abc')[0][0], 'Fed')
