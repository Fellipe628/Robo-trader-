"""Pesquisa de entradas compradas. Sem acesso à rede, conta ou corretora."""
from math import ceil, floor, isfinite
from statistics import fmean, median

CRIPTOS = {"BTC", "ETH"}


def _dados(linhas):
    saida = []
    for linha in linhas:
        b = {k: float(linha[k]) for k in "tohlc"}
        b["v"] = float(linha.get("v") or 0)
        if not all(map(isfinite, b.values())) or b["v"] < 0:
            raise ValueError
        if not 0 < b["l"] <= min(b["o"], b["c"]) <= max(b["o"], b["c"]) <= b["h"]:
            raise ValueError
        if b["t"] < 0 or not b["t"].is_integer() or (saida and b["t"] <= saida[-1]["t"]):
            raise ValueError
        b["t"] = int(b["t"])
        saida.append(b)
    return saida


def _tr(barras):
    return [max(b["h"], ant["c"]) - min(b["l"], ant["c"])
            for ant, b in zip(barras, barras[1:])]


def _tendencia(precos, curta, longa):
    diferenca = fmean(precos[-curta:]) / fmean(precos[-longa:]) - 1
    return int(diferenca > 0.0002) - int(diferenca < -0.0002)


def _horas(barras):
    grupos = {}
    for b in barras:
        grupos.setdefault(b["t"] // 3600, []).append(b)
    return [g[-1]["c"] for g in grupos.values()
            if len(g) == 4 and g[-1]["t"] - g[0]["t"] == 2700]


def _relativa(indice, janela):
    # Exige as mesmas barras na referência, sem deslocar séries para casar preços.
    try:
        cot = {int(b["t"]): float(b["c"]) for b in indice}
        precos = [cot[b["t"]] for b in janela]
        if min(precos) > 0 and all(map(isfinite, precos)):
            return janela[-1]["c"] / janela[0]["c"] - precos[-1] / precos[0]
    except (ValueError, KeyError, TypeError, OverflowError):
        pass
    return None


def avaliar(ativo, barras, dias, indice, contexto):
    """Barras em ordem crescente. t é a abertura UTC em segundos. Ver SINAIS.md."""
    r = dict(apto=False, regime="indefinido", estrategia="aguardar")

    def parar(motivo):
        return dict(r, motivo=motivo, apto=False)

    cripto = ativo in CRIPTOS
    deslocamento = 0 if cripto else 10800

    def dia(b):
        return (b["t"] - deslocamento) // 86400

    try:
        agora = float(contexto.get("agora", float("inf")))
        if "agora" in contexto and not isfinite(agora):
            raise ValueError
        risco = float(contexto.get("risco", 0))
        macro = float(contexto.get("macro", 0))
        custo = float(contexto.get("custo_lado", .0015))
        if risco not in (0, 1, 2) or not -1 <= macro <= 1 or not 0 <= custo < .05:
            raise ValueError
        bs = _dados([b for b in barras if float(b["t"]) + 900 <= agora])
        if len(bs) < 32:
            return parar("Menos de 32 barras de 15 minutos.")
        fim = bs[-1]
        if isfinite(agora) and (agora - fim["t"] - 900 > 2100 or
                              dia(fim) != (agora - deslocamento) // 86400):
            return parar("Última barra de 15 minutos está desatualizada.")
        ds = _dados([d for d in dias if float(d["t"]) < dia(fim) * 86400])
        if len(ds) < 24 or len(set(map(dia, ds))) != len(ds):
            return parar("Histórico diário insuficiente ou duplicado.")
        if fim["t"] - ds[-1]["t"] > (3 if cripto else 7) * 86400:
            return parar("Histórico diário desatualizado.")
        if any(b["t"] % 900 for b in bs):
            return parar("Horários das barras desalinhados.")
    except (KeyError, ValueError, TypeError, OverflowError):
        return parar("Dados inválidos ou fora de ordem.")

    sessao = [b for b in bs if dia(b) == dia(fim)]
    if len(sessao) < 3:
        return parar("Aguardar três barras fechadas da sessão.")
    janela = sessao[-5:]
    if any(b["t"] - a["t"] != 900 for a, b in zip(janela, janela[1:])):
        return parar("Lacuna nas barras mais recentes.")
    horas = _horas(bs)
    if len(horas) < 6:
        return parar("Menos de seis horas completas no histórico.")
    p = fim["c"]
    atr = fmean(_tr(bs[-15:]))
    trs = _tr(ds)
    atr_dia = fmean(trs[-14:])
    if min(atr, atr_dia) <= 0:
        return parar("Sem oscilação mensurável.")
    serie = [fmean(trs[i-14:i]) / ds[i]["c"] for i in range(14, len(ds))]
    percentil = sum(x < serie[-1] for x in serie[:-1]) / (len(serie)-1)
    m15 = _tendencia([b["c"] for b in bs], 3, 8)
    h1 = _tendencia(horas, 2, 6)
    d1 = _tendencia([b["c"] for b in ds], 5, 20)
    relativa = None if ativo == "BTC" else _relativa(indice, janela)
    volumes = [b["v"] for b in bs[:-1] if b["t"] % 86400 == fim["t"] % 86400 and b["v"] > 0]
    rvol = fim["v"] / median(volumes[-20:]) if len(volumes) >= 3 and fim["v"] else None
    total = sum(b["v"] for b in sessao)
    vwap = (sum((b["h"]+b["l"]+b["c"])/3 * b["v"] for b in sessao) / total
            if total and fim["v"] else None)
    base = vwap if vwap is not None else fmean(b["c"] for b in sessao[-8:])
    baixa = percentil <= .30
    regime = ("queda" if d1 < 0 and h1 < 0 else
              "alta gradual" if baixa and h1 > 0 else
              "compressão" if baixa else
              "volatilidade alta" if percentil >= .85 else
              "tendência" if h1 > 0 and d1 >= 0 else "lateral")
    r.update(regime=regime, atr=atr, atr_dia=atr_dia, percentil_atr=percentil,
             m15=m15, h1=h1, d1=d1, relativa=relativa, rvol=rvol, vwap=vwap)
    r.update(risco=int(risco), macro=macro, radar_disponivel=bool(contexto.get("disponivel")))
    if not cripto and fim["v"] <= 0:
        return parar("Sem negócios confirmados na última barra.")
    if risco == 2:
        return parar("Risco externo elevado. Aguardar nova avaliação.")
    if regime == "queda":
        return parar("Tendências de uma hora e diária negativas.")
    if p <= bs[-2]["c"] or p <= fim["o"]:
        return parar("Falta confirmação compradora em 15 minutos.")
    if fim["h"] - fim["l"] > 3 * atr:
        return parar("Movimento esticado. Aguardar estabilização.")

    resistencia = max(b["h"] for b in bs[-13:-1])
    suporte = min(b["l"] for b in bs[-13:-1])
    impulso = p > janela[0]["c"] and m15 > 0
    fluxo = rvol is not None and rvol >= 1.15
    destaque = relativa is not None and relativa >= .001
    confirma = impulso and h1 > 0 and p > base
    if p > resistencia and impulso and (fluxo or destaque or (rvol is None and h1 > 0)):
        estrategia = "rompimento"
    elif confirma and baixa:
        estrategia = "alta gradual"
    elif confirma and min(b["l"] for b in janela[-3:]) <= base + .3 * atr:
        estrategia = "retomada"
    elif confirma and (d1 > 0 or fluxo or destaque):
        estrategia = "continuação"
    elif (h1 >= 0 and d1 >= 0 and bs[-2]["l"] <= suporte + .4 * atr
          and p < base and (fluxo or destaque)):
        estrategia = "reversão"
    else:
        return parar("Falta confirmação da tendência ou da recuperação.")
    r["estrategia"] = estrategia
    # Risco moderado e macro adverso pedem evidência adicional, sem veto uniforme.
    if (risco == 1 or macro <= -.6 or regime == "volatilidade alta") and not (
            fluxo or destaque or (confirma and d1 > 0 and p > resistencia)):
        return parar("Cenário adverso. Falta força relativa, volume ou rompimento confirmado.")
    if rvol is not None and rvol < .45:
        return parar("Volume muito baixo para este horário.")

    tick = .00000001 if cripto else .01
    gatilho = round(ceil((fim["h"] + max(tick, .06 * atr)) / tick - 1e-8) * tick, 8)
    piso = min(b["l"] for b in bs[-2:]) - .12 * atr
    stop = round(floor(min(piso, gatilho - 1.5 * atr) / tick) * tick, 8)
    dist = gatilho - stop
    if stop <= 0 or dist / gatilho > (.045 if cripto else .03):
        return parar("Distância ao stop excede o limite da pesquisa.")
    # Alvo limitado pela amplitude diária. Não alargar o alvo para fabricar relação favorável.
    limite = base if estrategia == "reversão" else gatilho + .85 * atr_dia
    alvo = round(floor(min(limite, gatilho + 2.6 * dist) / tick) * tick, 8)
    rr = (alvo*(1-custo) - gatilho*(1+custo)) / (gatilho*(1+custo) - stop*(1-custo))
    r.update(gatilho=gatilho, stop=stop, alvo=alvo, rr=round(rr, 4))
    if rr < 1.15:
        return parar("Potencial insuficiente após custos simulados.")
    sinais = ["recuperação do suporte" if estrategia == "reversão" else
              "preço acima da média ponderada" if vwap else "preço acima da média curta"]
    if estrategia == "rompimento":
        sinais = ["superação da resistência"]
    if destaque:
        sinais.append("força frente à referência")
    if fluxo:
        sinais.append("volume acima do habitual")
    if rvol is None:
        sinais.append("volume relativo indisponível")
    if not contexto.get("disponivel", False):
        sinais.append("radar indisponível")
    return dict(r, apto=True, motivo=" • ".join(sinais))
