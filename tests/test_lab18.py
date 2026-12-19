from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
import json

from lab18 import Observacao, Par, auditar, em_sessao, ler, parear, progressivo


class TestLab(unittest.TestCase):
    def test_janela_precisa_cotacao_e_custo(self):
        grupo = [Observacao(100, 'BTC', 100, 'ENTRADA'),
                 Observacao(14500, 'BTC', 999, 'AGUARDAR', cotacao=14499),
                 Observacao(18100, 'BTC', 100, 'AGUARDAR', cotacao=18000)]
        pares = list(parear(grupo[::-1], 4, .0015, 60))
        self.assertEqual(len(pares), 1)
        self.assertEqual(pares[0].bruto, 0)
        self.assertAlmostEqual(pares[0].liquido, -.3 / 1.0015)
        self.assertEqual(list(parear(grupo, 4, 0, 59)), [])

    def test_mercados_e_baselines(self):
        obs = [Observacao(100, 'BTC', 5, 'COMPRA', -1),
               Observacao(14500, 'BTC', 4, 'NEUTRO'),
               Observacao(100, 'WEGE3', 4, 'COMPRA'),
               Observacao(14500, 'WEGE3', 6, 'NEUTRO')]
        x = auditar(obs, legado=True)
        self.assertEqual(x["B3"]["4h"]["direcao"]["acertos"], 1)
        self.assertEqual(x["Cripto"]["4h"]["direcao"]["acertos"], 0)
        self.assertEqual(x["B3"]["4h"]["lstm"]["n"], 0)
        self.assertEqual(x["Cripto"]["4h"]["lstm"]["acertos"], 1)
        self.assertEqual(x["B3"]["24h"]["todos"]["avaliados"], 0)

    def test_filtra_feriado_e_pre_abertura(self):
        def obs(dia, hora):
            t = datetime(2026, 11, dia, hora, tzinfo=timezone.utc).timestamp()
            return Observacao(t, 'ITUB4', 40, 'COMPRA')
        self.assertEqual(em_sessao([obs(20, 14), obs(30, 12), obs(30, 14)]), [obs(30, 14)])

    def test_duplicados_e_precos_invalidos(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / 'dados.jsonl'
            item = dict(ativo='BTC', hora=3000, cotacao=2999, preco=2, status='ENTRADA')
            r = [item, item, dict(item, preco=3), dict(item, cotacao=3001),
                 dict(item, hora=3002), dict(item, preco='nan')]
            arquivo.write_text('\n'.join(map(json.dumps, r)), encoding='utf-8')
            obs, c = ler([arquivo])
            self.assertEqual(len(obs), 1)
            self.assertEqual(c, dict(linhas=6, duplicadas=1, conflitos=1, invalidas=2))

    def test_teste_futuro_sem_contaminar_selecao(self):
        def par(t, ganho):
            return Par(Observacao(t, 'BTC', 10, 'ENTRADA'), t+10, ganho, ganho, 0)
        dados = [par(1, 1), par(2, -99), par(20, -3), par(35, 7)]
        r = progressivo(dados, minimo=1)
        self.assertEqual(r["todas_entradas_elegiveis"]["avaliados"], 2)
        self.assertEqual(r["historico_positivo"]["avaliados"], 1)
        self.assertEqual(r["media_com_zero_nas_recusas_pct"], -1.5)
