"""Auditoria independente, local e somente leitura. Veja LAB.md."""
import argparse
import csv
import json
import math
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean

UTC = timezone.utc
MERCADOS = ("B3", "Cripto")


@dataclass(frozen=True)
class Observacao:
    t: float
    ativo: str
    preco: float
    status: str
    lstm: int = 0
    estrategia: str = ""
    regime: str = ""
    motivo: str = ""
    risco: str = ""
    macro: str = ""
    cotacao: float = 0.0

    @property
    def mercado(self):
        return "Cripto" if self.ativo in ("BTC", "ETH") else "B3"


@dataclass(frozen=True)
class Par:
    sinal: Observacao
    fim: float
    bruto: float
    liquido: float
    atraso_min: float


def numero(x):
    if isinstance(x, bool):
        raise ValueError("booleano")
    n = float(x)
    if not math.isfinite(n):
        raise ValueError("número não finito")
    return n


def ler_linha(linha, legado):
    if legado:
        d = datetime.fromisoformat(linha.get("DataHora_UTC") or linha["DataHora"])
        t = (d if d.tzinfo else d.replace(tzinfo=UTC)).timestamp()
        s = linha["Veredito"].upper()
        status = "COMPRA" if "COMPR" in s else "VENDA" if "VEND" in s else "NEUTRO"
        try:
            pred = numero(linha.get("LSTM_variacao"))
        except (TypeError, ValueError):
            pred = 0
        o = Observacao(t, linha["Ativo"].strip().upper(), numero(linha["Preco"]),
                       status, (pred > 0) - (pred < 0))
    else:
        t = numero(linha["hora"])
        datetime.fromtimestamp(t, UTC)  # rejeita milissegundos e datas fora da faixa
        status = linha["status"].strip().upper()
        if status not in {"PLANO", "ENTRADA", "BLOQUEADO", "AGUARDAR", "ABERTO",
                          "SAIDA", "CANCELADO"}:
            raise ValueError("estado desconhecido")
        macro = numero(linha.get("macro") or 0)
        cotacao = numero(linha["cotacao"])
        if not 0 <= t - cotacao <= 1200:
            raise ValueError("cotação ausente, antiga ou futura")
        o = Observacao(t, linha["ativo"].strip().upper(), numero(linha["preco"]),
                       status, 0, str(linha.get("estrategia") or "sem estratégia"),
                       str(linha.get("regime") or "sem regime"), str(linha.get("motivo", "")),
                       str(linha.get("risco", "?")),
                       "negativo" if macro < 0 else "positivo" if macro > 0 else "zero", cotacao)
    if o.preco <= 0 or not o.ativo or t <= 0:
        raise ValueError("preço, ativo ou hora inválidos")
    return o


def ler(arquivos, legado=False):
    unicos, contagem = {}, Counter()
    for arq in arquivos:
        with Path(arq).open(encoding="utf-8-sig", newline="") as f:
            for linha in (csv.DictReader(f) if legado else f):
                contagem["linhas"] += 1
                try:
                    o = ler_linha(linha if legado else json.loads(linha), legado)
                except (TypeError, KeyError, ValueError, AttributeError, OSError, OverflowError):
                    contagem["invalidas"] += 1
                    continue
                k = o.ativo, o.t
                if k not in unicos:
                    unicos[k] = o
                elif unicos[k] == o:
                    contagem["duplicadas"] += 1
                else:
                    unicos[k] = None
                    contagem["conflitos"] += 1
    return sorted((o for o in unicos.values() if o), key=lambda x: x.t), dict(contagem)


def parear(observacoes, horas, custo, tolerancia):
    """Uma etiqueta por origem e ativo, com o primeiro preço no intervalo futuro."""
    grupos = defaultdict(list)
    for o in observacoes:
        grupos[o.ativo].append(o)
    for grupo in grupos.values():
        grupo.sort(key=lambda o: o.t)
        ts = [o.t for o in grupo]
        for o in grupo:
            alvo = o.t + horas * 3600
            j = bisect_left(ts, alvo)
            while j < len(ts) and grupo[j].cotacao and grupo[j].cotacao < alvo:
                j += 1
            if j == len(ts) or ts[j] > alvo + tolerancia * 60:
                continue
            razao = grupo[j].preco / o.preco
            yield Par(o, ts[j], 100 * (razao - 1),
                      100 * (razao * (1 - custo) / (1 + custo) - 1),
                      (ts[j] - alvo) / 60)


def sem_sobreposicao(pares):
    fim = {}
    for p in sorted(pares, key=lambda r: r.sinal.t):
        a = p.sinal.ativo
        if p.sinal.t >= fim.get(a, -1):
            yield p
            fim[a] = p.fim


def media(xs):
    return round(fmean(xs), 5) if xs else None


def resumo(pares):
    return {
        "avaliados": len(pares),
        "instantes": len({p.sinal.t for p in pares}),
        "altas": sum(p.bruto > 0 for p in pares),
        "quedas": sum(p.bruto < 0 for p in pares),
        "positivos_liquidos_compra": sum(p.liquido > 0 for p in pares),
        "retorno_medio_compra_pct": media([p.liquido for p in pares]),
        "atraso_medio_min": media([p.atraso_min for p in pares]),
    }


def direcao(pares, prever):
    dados = [(p, prever(p)) for p in pares if prever(p)]
    acertos = sum(p.bruto * sinal > 0 for p, sinal in dados)
    return {"n": len(dados), "acertos": acertos,
            "acerto_pct": round(100 * acertos / len(dados), 2) if dados else None,
            "sempre_alta": sum(p.bruto > 0 for p, _ in dados),
            "sempre_queda": sum(p.bruto < 0 for p, _ in dados)}


def progressivo(pares, minimo=20):
    """Compara duas regras sobre os mesmos testes, só com rótulos já conhecidos."""
    grupos = defaultdict(list)
    for p in pares:
        grupos[p.sinal.ativo].append(p)
    referencia, selecionados = [], []
    for grupo in grupos.values():
        treino = {}
        for p in sem_sobreposicao(grupo):
            chave = p.sinal.estrategia, p.sinal.regime
            n, soma, ultimo = treino.get(chave, (0, 0.0, 0))
            if n >= minimo and ultimo < p.sinal.t:
                referencia.append(p)
                if soma / n > 0:
                    selecionados.append(p)
            treino[chave] = n + 1, soma + p.liquido, p.fim
    return {"minimo_anterior": minimo, "todas_entradas_elegiveis": resumo(referencia),
            "historico_positivo": resumo(selecionados),
            "media_com_zero_nas_recusas_pct": (
                round(sum(p.liquido for p in selecionados) / len(referencia), 5)
                if referencia else None)}


def analisar(obs, h, custo, tolerancia, legado=False):
    pares = list(parear(obs, h, custo, tolerancia))
    contagem = Counter(o.status for o in obs)
    saida = {"todos": resumo(pares), "sem_par": len(obs) - len(pares), "status": {}}
    for s, n in sorted(contagem.items()):
        grupo = [p for p in pares if p.sinal.status == s]
        saida["status"][s] = dict(resumo(grupo), origens=n,
                                  sem_sobreposicao=resumo(list(sem_sobreposicao(grupo))))
    if legado:
        saida["direcao"] = direcao(pares, lambda p: {"COMPRA": 1, "VENDA": -1}.get(p.sinal.status))
        saida["lstm"] = direcao(pares, lambda p: p.sinal.lstm)
        saida["previsoes_lstm_nao_nulas"] = sum(bool(o.lstm) for o in obs)
        return saida
    saida["progressivo"] = progressivo([p for p in pares if p.sinal.status == "ENTRADA"])
    for status in ("ENTRADA", "BLOQUEADO"):
        detalhe = saida["detalhe_" + status] = {}
        for coluna in ("ativo", "estrategia", "regime", "risco", "macro", "motivo"):
            grupos = defaultdict(list)
            for p in pares:
                if p.sinal.status == status:
                    grupos[getattr(p.sinal, coluna)].append(p)
            detalhe[coluna] = {k: resumo(v) for k, v in sorted(grupos.items())}
    return saida


def auditar(obs, custo=.0015, tolerancia=60, legado=False):
    return {mercado: {str(h) + "h": analisar([o for o in obs if o.mercado == mercado],
                                             h, custo, tolerancia, legado) for h in (4, 24)}
            for mercado in MERCADOS}


def exibir(nome, saida):
    print("\n", nome)
    for mercado, hs in saida.items():
        for prazo, d in hs.items():
            print(f"{mercado} {prazo} | {d['sem_par']} sem par")
            for s, r in d["status"].items():
                media_pct = r["retorno_medio_compra_pct"]
                retorno = "sem amostra" if media_pct is None else f"{media_pct:+.3f}%"
                print(f"  {s} | {r['avaliados']}/{r['origens']} avaliados em "
                      f"{r['instantes']} instantes | altas {r['altas']} | quedas {r['quedas']} | "
                      f"compra hipotética média líquida {retorno}")
            for chave in ("direcao", "lstm"):
                if chave in d:
                    r = d[chave]
                    print(f"  {chave} | {r['acertos']}/{r['n']} acertos | "
                          f"sempre alta {r['sempre_alta']} | sempre queda {r['sempre_queda']}")


def em_sessao(obs):
    from dados18 import sessao
    return [o for o in obs if o.mercado == "Cripto" or
            (sessao(datetime.fromtimestamp(o.t, UTC)) and
             sessao(datetime.fromtimestamp(o.cotacao or o.t, UTC)))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dados", type=Path, default=Path("dados18"))
    parser.add_argument("--legado", type=Path, default=Path("historico_sinais_v12.csv"))
    parser.add_argument("--custo-lado", type=float, default=.0015)
    parser.add_argument("--tolerancia", type=int, default=60)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.custo_lado < 1 or not 0 <= args.tolerancia <= 60:
        parser.error("Informe custo por lado em [0,1) e tolerância em minutos de 0 a 60.")
    resultado = {"custo_lado": args.custo_lado, "tolerancia_min": args.tolerancia}
    for legado, arquivos, nome in (
        (False, sorted(args.dados.glob("observacoes-????-??.jsonl")), "v18"),
        (True, [args.legado] if args.legado.is_file() else [], "legado_v12_v17_bruto")):
        obs, contagem = ler(arquivos, legado)
        validas = em_sessao(obs)
        contagem["fora_sessao"] = len(obs) - len(validas)
        if not legado:
            obs = validas
        dados = auditar(obs, args.custo_lado, args.tolerancia, legado)
        if legado:
            limpo = auditar(validas, args.custo_lado, args.tolerancia, True)
            resultado["legado_b3_em_sessao"] = limpo["B3"]
            if not args.json and obs:
                exibir("Legado após filtro de horário", {"B3": limpo["B3"]})
        resultado[nome] = {"arquivos": len(arquivos), "leitura": contagem, "analise": dados}
        if not args.json:
            print(f"\n{nome} | {len(arquivos)} arquivos | {contagem}")
            if obs:
                exibir(nome, dados)
            else:
                print("Sem observações válidas.")
    if args.json:
        print(json.dumps(resultado, ensure_ascii=False, allow_nan=False, indent=2))
    else:
        print("\nHoras corridas. Legado bruto inclui horários inválidos. "
              "Compras hipotéticas não equivalem ao resultado da carteira. Veja LAB.md.")


if __name__ == "__main__":
    main()
