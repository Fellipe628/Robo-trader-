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


# v18.1: dados publicos em reais, sem credenciais e sem envio de ordens.
import time

_MB_PARES = frozenset(("BTC-BRL", "ETH-BRL"))
_proxima_mb = 0.0


def _mb_get(caminho, **params):
    """Chamadas seriadas. Aguardar mais de 1 s entre inicios de requisicoes."""
    global _proxima_mb
    espera = _proxima_mb - time.monotonic()
    if espera > 0:
        time.sleep(espera)
    _proxima_mb = time.monotonic() + 1.1
    url = "https://api.mercadobitcoin.net/api/v4/" + caminho + "?" + urlencode(params)
    req = Request(url, headers={"User-Agent": "RoboTraderPesquisa/18.1", "Accept": "application/json"})
    with urlopen(req, timeout=4) as r:
        raw = r.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("resposta excessiva")
    return json.loads(raw)


def _segundos(x):
    # Aceita epoch inteiro em s, ms, us ou ns, nunca a hora local da coleta.
    t = int(x)
    while t >= 10**12:
        t //= 1000
    if not 10**9 <= t < 10**10:
        raise ValueError("timestamp fora de escala")
    return t


def _mercado(ticker, intervalo, periodo):
    if ticker not in _MB_PARES or (intervalo, periodo) not in (
            ("15m", "5d"), ("15m", "1mo"), ("1d", "1y")):
        raise ValueError("par ou janela desconhecida")
    meta = dict(symbol=ticker, currency="BRL", dataGranularity=intervalo, fonte="MB")
    if periodo == "5d":
        try:
            trades = _mb_get(ticker + "/trades", limit=100)
            if not isinstance(trades, list):
                raise ValueError("formato de negocios")
            meta["negocios"] = trades
        except Exception as exc:
            if isinstance(exc, HTTPError) and exc.code == 429:
                raise
            print("MB negocios indisponiveis", ticker, type(exc).__name__, getattr(exc, "code", ""))
    fim = int(time.time())
    registros = {}
    # O replay usa ate 30 dias. As execucoes normais usam somente uma pagina.
    for _ in range(6 if periodo == "1mo" else 1):
        try:
            bloco = _mb_get("candles", symbol=ticker, resolution=intervalo,
                            to=fim, countback=366 if intervalo == "1d" else 480)
            if not isinstance(bloco, dict) or not all(isinstance(bloco.get(k), list) for k in "tohlcv"):
                raise ValueError("formato de barras")
            if len({len(bloco[k]) for k in "tohlcv"}) != 1:
                raise ValueError("series desalinhadas")
            for i, valor in enumerate(bloco["t"]):
                ts = _segundos(valor)
                if ts <= fim:
                    registros[ts] = tuple(bloco[k][i] for k in "ohlcv")
            if not registros or min(registros) >= fim:
                break
            fim = min(registros)-1
        except Exception as exc:
            if isinstance(exc, HTTPError) and exc.code == 429:
                raise
            print("MB barras indisponiveis", ticker, intervalo, type(exc).__name__, getattr(exc, "code", ""))
            if periodo != "5d":
                raise
            break
    tempos = sorted(registros)
    campos = {k: [registros[t][i] for t in tempos]
              for i,k in enumerate(("open", "high", "low", "close", "volume"))}
    return dict(meta=meta, timestamp=tempos, indicators={"quote":[campos]})


def _preco_mb(meta, agora):
    if meta.get("symbol") not in _MB_PARES or meta.get("currency") != "BRL":
        return None, 0, "identificacao MB invalida"
    validos = []
    for negocio in meta.get("negocios", []):
        try:
            t = _segundos(negocio["date"])
            p = float(negocio["price"])
            if 0 <= agora-t <= IDADE_MAX and math.isfinite(p) and p > 0:
                validos.append((t, int(negocio.get("tid", 0)), p))
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    if not validos:
        return None, 0, "MB sem negocio verificavel nos ultimos 20 min"
    t, _, p = max(validos)
    return p, t, ""


def _baixar(ticker, intervalo, periodo):
    if ticker in _MB_PARES:
        return _mercado(ticker, intervalo, periodo)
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
    pendentes = {pool.submit(_baixar, *job): job for job in tarefas if job[0] not in _MB_PARES}
    prontos, _ = wait(pendentes, timeout=18)
    pool.shutdown(wait=False, cancel_futures=True)
    resultado = {}
    for futuro in prontos:
        try:
            resultado[pendentes[futuro]] = futuro.result()
        except HTTPError as e:
            if e.code == 429:
                resultado["limite"] = True
                resultado["limite_yahoo"] = True
            print("Falha HTTP", pendentes[futuro], e.code)
        except Exception as e:
            print("Falha de coleta", pendentes[futuro], type(e).__name__)
    for job in tarefas:
        if job[0] not in _MB_PARES:
            continue
        try:
            resultado[job] = _baixar(*job)
        except HTTPError as exc:
            print("Falha HTTP MB", job, exc.code)
            if exc.code == 429:
                resultado["limite_mb"] = True
                resultado["limite"] = True  # sinal de interrupcao para o replay
                break
        except Exception as exc:
            print("Falha MB", job, type(exc).__name__)
    return resultado


def _cotacao(item, agora, bolsa=False):
    try:
        meta = item["meta"]
        if meta.get("fonte") == "MB":
            return _preco_mb(meta, agora)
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
    pausa_y = state.get("yahoo_aguardar_ate", 0) > agora
    pausa_mb = state.get("mb_aguardar_ate", 0) > agora
    if pausa_y and pausa_mb:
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
    tarefas = [j for j in tarefas if not (pausa_mb if j[0] in _MB_PARES else pausa_y)]
    recebidos = _lote(tarefas) if tarefas else {}
    if recebidos.get("limite_mb"):
        state["mb_aguardar_ate"] = agora + 1800
    if recebidos.get("limite_yahoo") or (recebidos.get("limite") and not recebidos.get("limite_mb")):
        if not recebidos.get("limite_yahoo"):
            state["mb_aguardar_ate"] = agora + 1800
        state["yahoo_aguardar_ate"] = agora + 1800
    for a in alvos:
        r = dados[a]
        bolsa = a not in CRIPTO
        if (pausa_y if bolsa else pausa_mb):
            r["erro"] = "pausa do provedor apos HTTP 429"
            continue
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
        if not bolsa and src.get("meta", {}).get("fonte") == "MB":
            print("Mercado Bitcoin", a, "BRL", round(p, 2), "| atraso (s)", agora-t,
                  "| barras 15m", len(r["barras"]), "| dias", len(r["dias"]))
        if None in (sinais if bolsa else sinais[:1]):
            faltas.append("macro parcial")
        if faltas:
            r["aviso"] = "Sem dados completos: " + ", ".join(faltas)
    return dados
