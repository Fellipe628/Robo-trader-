"""Coleta de observações em reais. Não acessa corretoras ou Telegram."""
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date, datetime, timedelta, timezone
import json
import math
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

BRT = ZoneInfo("America/Sao_Paulo")
UTC = timezone.utc
CRIPTO = {"BTC", "ETH"}
FERIADOS = {
    2026: frozenset("0101 0216 0217 0403 0421 0501 0604 0907 1012 1102 1120 1224 1225 1231".split()),
    2027: frozenset("0101 0208 0209 0326 0421 0527 0907 1012 1102 1115 1224 1231".split()),
}
CINZAS = {date(2026, 2, 18), date(2027, 2, 10)}
IDADE_MAX = 20 * 60


def _pregao(d):
    return d.weekday() < 5 and d.year in FERIADOS and d.strftime("%m%d") not in FERIADOS[d.year]


def sessao(now):
    """Somente sessão contínua. Calendário e limitações em DADOS.md."""
    if now.tzinfo is None or now.utcoffset() is None:
        return False
    local = now.astimezone(BRT)
    d = local.date()
    if not _pregao(d):
        return False
    inicio = 13 if d in CINZAS else 10
    curto = date(2026, 3, 9) <= d < date(2026, 11, 3) or d >= date(2027, 3, 1)
    fim = 16 if curto else 17
    return (inicio, 0) <= (local.hour, local.minute) < (fim, 55)


def _ticker(a):
    return a + ("-BRL" if a in CRIPTO else ".SA")


def _baixar(ticker, intervalo, periodo):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(ticker, safe="")
    params = urlencode(dict(interval=intervalo, range=periodo, includePrePost="false"))
    req = Request(url + "?" + params, headers={"User-Agent": "Mozilla/5.0 (compatible; MonitorB3/18)"})
    with urlopen(req, timeout=3) as r:
        raw = r.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("resposta excessiva")
    chart = json.loads(raw)["chart"]
    if chart.get("error"):
        raise ValueError("serviço indisponível")
    item = chart["result"][0]
    if item["meta"]["symbol"].upper() != ticker or item["meta"].get("dataGranularity") != intervalo:
        raise ValueError("identificação incompatível")
    if ticker.endswith((".SA", "-BRL")) and item["meta"].get("currency") != "BRL":
        raise ValueError("moeda incorreta")
    return item


def _lote(tarefas):
    if not tarefas:
        return {}
    pool = ThreadPoolExecutor(max_workers=5)
    pendentes = {pool.submit(_baixar, *job): job for job in tarefas}
    prontos, _ = wait(pendentes, timeout=18)
    pool.shutdown(wait=False, cancel_futures=True)
    resultado = {}
    for futuro in prontos:
        try:
            resultado[pendentes[futuro]] = futuro.result()
        except HTTPError as e:
            if e.code == 429:
                resultado["limite"] = True
            print("Falha HTTP", pendentes[futuro], e.code)
        except Exception as e:
            print("Falha de coleta", pendentes[futuro], type(e).__name__)
    return resultado


def _cotacao(item, agora, bolsa=False):
    try:
        meta = item["meta"]
        p = float(meta["regularMarketPrice"])
        t = int(meta["regularMarketTime"])
        if not math.isfinite(p) or p <= 0:
            return None, t, "preço inválido"
        if not 0 <= agora - t <= IDADE_MAX:
            return None, t, "cotação vencida ou futura"
        if bolsa and not sessao(datetime.fromtimestamp(t, UTC)):
            return None, t, "cotação fora da sessão"
        return p, t, ""
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None, 0, "sem cotação verificável"


def _barras(item, limite, bolsa, diario=False):
    """Sem a barra em formação, inclusive quando a bolsa divulga o preço com atraso."""
    saida = {}
    zona = BRT if bolsa else UTC
    hoje = datetime.fromtimestamp(limite, zona).date()
    try:
        valores = item["indicators"]["quote"][0]
        ts = item["timestamp"]
        if not isinstance(ts, list):
            return []
    except (KeyError, TypeError, IndexError):
        return []
    for i, tempo in enumerate(ts):
        try:
            t = int(tempo)
            dt = datetime.fromtimestamp(t, zona)
            if diario:
                if dt.date() >= hoje or (bolsa and dt.year in FERIADOS and not _pregao(dt.date())):
                    continue
            else:
                if t % 900 or t + 900 > limite:
                    continue
                if bolsa and not (sessao(dt) and sessao(dt + timedelta(seconds=899))):
                    continue
            o, h, l, c = [float(valores[n][i]) for n in ("open", "high", "low", "close")]
            volume = valores.get("volume")
            v = float((volume[i] if volume else 0) or 0)
            if not all(map(math.isfinite, (o, h, l, c, v))) or v < 0:
                continue
            if 0 < l <= min(o, c) <= max(o, c) <= h:
                saida[t] = dict(t=t, o=o, h=h, l=l, c=c, v=v)
        except (KeyError, ValueError, TypeError, IndexError, OverflowError, OSError, AttributeError):
            continue
    return [saida[t] for t in sorted(saida)]


def _intraday(item, t, bolsa):
    barras = _barras(item, t, bolsa)
    if not barras or t - barras[-1]["t"] >= 1800:
        return []
    return barras


def _anterior(agora, bolsa):
    d = agora.astimezone(BRT if bolsa else UTC).date() - timedelta(days=1)
    if bolsa:
        while d.year in FERIADOS and not _pregao(d):
            d -= timedelta(days=1)
    return d


def _macro(item, agora):
    """Retorno diário relativo ao fechamento anterior, escalado a ±1 em ±2%."""
    p, _, _ = _cotacao(item, agora)
    if p is None:
        return None
    try:
        base = float(item["meta"]["chartPreviousClose"])
        if math.isfinite(base) and base > 0:
            return max(-1., min(1., (p / base - 1) * 50))
    except (KeyError, ValueError, TypeError, OverflowError):
        pass
    return None


def coletar(state, now, ativos):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("horário sem fuso")
    aberto = sessao(now)
    agora = int(now.timestamp())
    dados = {a: dict(barras=[], dias=[], indice=[], macro=0., preco=None,
                     timestamp=0, erro="fora da sessão B3", aviso="") for a in ativos}
    alvos = [a for a in dados if a in CRIPTO or aberto]
    if not alvos:
        return dados
    if state.get("yahoo_aguardar_ate", 0) > agora:
        for a in alvos:
            dados[a]["erro"] = "pausa do provedor após limite HTTP 429"
        return dados
    cache = state.setdefault("cache_dias18", {})
    acoes = any(a not in CRIPTO for a in alvos)
    intraday = {a: (_ticker(a), "15m", "5d" if a in CRIPTO else "1mo") for a in alvos}
    if "ETH" in alvos:
        intraday["BTC"] = ("BTC-BRL", "15m", "5d")
    if acoes:
        intraday["IBOV"] = ("^BVSP", "15m", "1mo")
    diario = {a: (_ticker(a), "1d", "1y") for a in alvos}
    chaves = {a: _anterior(now, a not in CRIPTO).isoformat() for a in alvos}
    tarefas = list(intraday.values())
    ambos = [("^GSPC", "15m", "1d")]
    if acoes:
        ambos.append(("BRL=X", "15m", "1d"))
    tarefas += ambos
    tarefas += [diario[a] for a in alvos if cache.get(a, {}).get("data") != chaves[a]]
    recebidos = _lote(tarefas)
    if recebidos.get("limite"):
        state["yahoo_aguardar_ate"] = agora + 1800
    for a in alvos:
        r = dados[a]
        bolsa = a not in CRIPTO
        src = recebidos.get(intraday[a])
        p, t, erro = _cotacao(src, agora, bolsa)
        r.update(preco=p, timestamp=t, erro=erro)
        if p is None:
            continue
        sinais = [_macro(recebidos.get(j), t) for j in ambos]
        if cache.get(a, {}).get("data") != chaves[a]:
            dias = _barras(recebidos.get(diario[a]), t, bolsa, diario=True)[-200:]
            if dias and datetime.fromtimestamp(dias[-1]["t"], BRT if bolsa else UTC).date().isoformat() == chaves[a]:
                cache[a] = {"data": chaves[a], "dias": dias}
        if cache.get(a, {}).get("data") == chaves[a]:
            r["dias"] = cache[a]["dias"]
        r["barras"] = _intraday(src, t, bolsa)
        if a != "BTC":
            ref = recebidos.get(intraday["IBOV" if bolsa else "BTC"])
            pi, ti, _ = _cotacao(ref, agora, bolsa)
            if pi is not None:
                r["indice"] = _intraday(ref, min(t, ti), bolsa)
        r["macro"] = round((sinais[0] or 0.) - (sinais[1] or 0.) * 0.5, 5) if bolsa else sinais[0] or 0.
        r["macro"] = max(-1., min(1., r["macro"]))
        faltas = [k for k in ("dias", "barras", "indice") if not r[k] and not (k == "indice" and a == "BTC")]
        if None in (sinais if bolsa else sinais[:1]):
            faltas.append("macro parcial")
        if faltas:
            r["aviso"] = "Sem dados completos: " + ", ".join(faltas)
    return dados
