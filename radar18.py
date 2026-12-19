"""Contexto textual interno. Não envia mensagens, não calcula preço-alvo."""
import hashlib
import json
import os
import queue
import re
import threading
import time
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

FONTES = {tema: f"https://agenciabrasil.ebc.com.br/rss/{tema}/feed.xml"
          for tema in ("economia", "politica", "internacional")}
FONTES["cripto"] = "https://www.coindesk.com/arc/outboundfeeds/rss/"
API = "https://api.apitube.io/v1/news/everything?per_page=10&title="
CHAVES = {
    "BTC": "bitcoin|btc", "ETH": "ethereum|ether|eth",
    "PETR4": "petrobras", "PRIO3": "prio|petro rio|petrorio",
    "VALE3": "mineradora vale|vale s a|vale sa|vale anuncia|vale registra|vale informa|vale suspende|vale sofre", "ITUB4": "itau|itau unibanco",
    "ITSA4": "itausa|itau", "BBAS3": "banco do brasil",
    "BBDC4": "bradesco", "B3SA3": "bolsa brasileira|b3",
    "WEGE3": "weg", "ABEV3": "ambev",
}
SETORES = (
    ("petróleo", "PETR4 PRIO3", "brent|petroleo|oil prices|opec|opep|refinaria|oil production"),
    ("mineração", "VALE3", "minerio de ferro|iron ore|siderurgia|barragem de rejeitos"),
    ("crédito", "BBDC4 ITUB4 ITSA4 BBAS3", "inadimplencia|credito rural|credito bancario|bancos brasileiros"),
    ("indústria", "WEGE3", "equipamentos eletricos|motores eletricos|maquinas industriais"),
    ("consumo", "ABEV3", "cevada|cervejarias|bebidas alcoolicas"),
    ("mercado de capitais", "B3SA3", "volume negociado|mercado de capitais|oferta publica de acoes"),
    ("criptoativos", "BTC ETH", "criptomoedas|criptoativos|crypto|stablecoin|crypto exchange|binance|coinbase"),
)
GRAVE = ("rompimento de barragem|ataque cibernetico|ransomware|hackeada|hacked|"
         "decreta falencia|files for bankruptcy|intervencao federal|"
         "producao interrompida|paralisacao da producao|suspensao das negociacoes|"
         "saques suspensos|withdrawals halted|network outage|trading halted|producao suspensa")
EVENTO = ("dividendos|balanco|lucro|resultados|prejuizo|fusao|aquisicao|investigacao|"
          "greve|regulacao|regulation|earnings|profit|loss|etf|vazamento|sanctions|"
          "sancoes|embargo|tarifas|alta|queda|desaba|sobe|cai|recua|avanca|fraude|"
          "rises|falls|rally|crash|recorde|record high|record low|tariffs|investimento|"
          "presidente|diretoria|demissao|renuncia|acidente|apagao|interrupcao")
GLOBAL = ("federal reserve|fomc|juros nos eua|us inflation|fed rates|fed rate|"
          "us interest rates|guerra comercial|trade war|estreito de ormuz|strait of hormuz")
BRASIL = ("copom|selic|ipca|ibovespa|banco central do brasil|meta fiscal|arcabouco fiscal|"
          "reforma tributaria|taxa de juros no brasil|pib do brasil|dolar comercial|"
          "eleicoes presidenciais no brasil|impeachment do presidente do brasil")
CHOQUE = "furacao|inundacao|enchente|terremoto|tsunami|seca extrema|war|guerra|conflito|bombardeio|pandemia|desastre"
INCERTO = ("pode|podera|risco|temor|temores|nao|nega|negou|evita|simulado|falso|rumor|"
           "rumors|denies|could|may|false|avoids|no attack|no evidence|no outage|no trading halt|no bankruptcy|no hack|not|retoma|retomada|resumes|apos|after")


def _texto(s):
    bruto = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return " " + re.sub("[^a-z0-9]+", " ", bruto.lower()).strip() + " "


def _tem(s, opcoes):
    return any(" " + termo + " " in s for termo in opcoes.split("|"))


def classificar(titulo, ativo, confiavel=False):
    s = _texto(titulo)
    if _tem(s, "patrocinado|advertorial|sponsored|cassino|apostas|horoscopo|loteria|betting|futebol|campeonato|gol da rodada"):
        return 0, ""
    direto = _tem(s, ativo.lower() + "|" + CHAVES.get(ativo, ""))
    setor = next((nome for nome, ativos, termos in SETORES if ativo in ativos.split() and _tem(s, termos)), "")
    if direto or setor:
        motivo = "evento no ativo" if direto else "setor de " + setor
        if _tem(s, GRAVE):
            grave = direto and confiavel and "?" not in titulo and not _tem(s, INCERTO)
            return (2 if grave else 1), motivo
        if _tem(s, EVENTO) or _tem(s, CHOQUE):
            return 1, motivo
    if _tem(s, GLOBAL):
        return 1, "cenário internacional"
    if ativo not in ("BTC", "ETH") and _tem(s, BRASIL):
        return 1, "economia ou política brasileira"
    if _tem(s, CHOQUE) and _tem(s, "comercio global|cadeia de suprimentos|mercados globais|global markets|global supply|economia mundial"):
        return 1, "choque internacional"
    return 0, ""


class _SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _baixar(url, chave):
    headers = {"User-Agent": "Radar18/1.0", "Accept-Encoding": "identity"}
    if chave:
        headers["X-API-Key"] = chave
    with build_opener(_SemRedirecionamento()).open(Request(url, headers=headers), timeout=4) as resp:
        dados = resp.read(1_500_001)
    if len(dados) > 1_500_000:
        raise ValueError("resposta excede limite")
    if chave:
        obj = json.loads(dados)
        if isinstance(obj, dict):
            obj = obj.get("results", obj.get("data", obj.get("articles")))
        if not isinstance(obj, list):
            raise ValueError("formato APITube")
        return [(i.get("title"), i.get("published_at") or i.get("publishedAt")) for i in obj[:10] if isinstance(i, dict)]
    if b"<!DOCTYPE" in dados.upper() or b"<!ENTITY" in dados.upper():
        raise ValueError("DTD")
    itens = ElementTree.fromstring(dados).findall(".//item")
    if not itens:
        raise ValueError("feed vazio")
    return [(i.findtext("title"), i.findtext("pubDate")) for i in itens[:60]]


def _consultar(fontes, prazo=7):
    # O prazo global inclui DNS e conexão. As threads não escrevem no estado.
    fila = queue.Queue()
    fim = time.monotonic() + prazo

    def tarefa(nome, url, chave):
        try:
            fila.put((nome, _baixar(url, chave)))
        except Exception:
            fila.put((nome, None))

    for nome, (url, chave) in fontes.items():
        threading.Thread(target=tarefa, args=(nome, url, chave), daemon=True).start()
    respostas = {}
    for _ in fontes:
        try:
            nome, valor = fila.get(timeout=max(0, fim - time.monotonic()))
        except queue.Empty:
            break
        if valor is not None:
            respostas[nome] = valor
    return respostas


def _data(data):
    try:
        try:
            dt = datetime.fromisoformat(str(data))
        except ValueError:
            dt = parsedate_to_datetime(str(data))
        return dt.timestamp() if dt.tzinfo else None
    except (TypeError, IndexError, ValueError, OverflowError, OSError):
        return None


def atualizar(state, now, ativos):
    """Atualiza apenas state['radar18']. O chamador persiste o estado."""
    if now.tzinfo is None:
        raise ValueError("horário sem fuso")
    now = now.astimezone(timezone.utc)
    ts = int(now.timestamp())
    r = state.setdefault("radar18", {})
    fontes = {}
    if ts - r.get("tentativa", 0) >= 1800:
        fontes.update({k: (v, "") for k, v in FONTES.items()})
        r["tentativa"] = ts
    chave = os.getenv("APITUBE_KEY", "").strip()
    dia = now.date().isoformat()
    if r.get("dia") != dia:
        r.update(dia=dia, janelas=[])
    janela = now.hour // 12
    if chave and janela not in r["janelas"]:
        r["janelas"].append(janela)
        for termo in (("bitcoin", "brasil"), ("ethereum", "petrobras"))[janela]:
            fontes["api_" + termo] = (API + termo, chave)
    eventos = r.setdefault("eventos", {})
    ok = r.setdefault("ok", {})
    respostas = _consultar(fontes) if fontes else {}
    for fonte in fontes:
        validos = 0
        ultimo = 0
        for titulo, data in respostas.get(fonte, []):
            if not isinstance(titulo, str) or not titulo.strip():
                continue
            titulo = titulo[:360]
            pub = _data(data)
            if pub is None or not 0 <= ts - pub < 86400:
                continue
            validos += 1
            ultimo = max(ultimo, int(pub))
            confiavel = fonte in FONTES
            marcas = {a: classificar(titulo, a, confiavel) for a in sorted(set(ativos) | CHAVES.keys())}
            marcas = {a: list(m) for a, m in marcas.items() if m[0]}
            if not marcas:
                continue
            codigo = hashlib.sha256(_texto(titulo).encode()).hexdigest()[:24]
            antigo = eventos.get(codigo)
            if antigo and (antigo["fonte"] in FONTES or not confiavel):
                continue
            eventos[codigo] = {"pub": int(pub), "visto": ts, "fonte": fonte, "marcas": marcas}
        if validos:
            ok[fonte] = ts
            r.setdefault("publicacao", {})[fonte] = ultimo
        r.setdefault("ultimos", {})[fonte] = validos if fonte in respostas else -1
    r["eventos"] = dict(sorted(((k, v) for k, v in eventos.items() if 0 <= ts - v["pub"] < 86400),
                                key=lambda par: par[1]["pub"])[-180:])
    saida = {}
    for a in ativos:
        escopo = ("cripto", "api_bitcoin", "api_ethereum") if a in ("BTC", "ETH") else ("economia", "politica", "api_brasil", "api_petrobras")
        disponivel = any(0 <= ts - ok.get(f, 0) < (43200 if f.startswith("api_") else 5400) and
                         0 <= ts - r.get("publicacao", {}).get(f, 0) < 86400 for f in escopo)
        achados = []
        for ev in r["eventos"].values():
            if a in ev["marcas"]:
                n, motivo = ev["marcas"][a]
                if ts - ev["pub"] >= 14400:
                    n = 1
                # Manchetes macro recorrentes não devem apertar os filtros do dia inteiro.
                if motivo in ("cenário internacional", "economia ou política brasileira", "choque internacional") and ts - ev["pub"] >= 14400:
                    n = 0
                    motivo = "contexto macro anterior"
                achados.append((n, ev["pub"], motivo))
        n, _, motivo = max(achados, default=(0, 0, "sem evento relevante" if disponivel else "cobertura insuficiente"))
        r.setdefault("volume", {})[a] = {
            "ultimas_6h": sum(ts - p < 21600 for _, p, _ in achados),
            "anteriores_6h": sum(21600 <= ts - p < 43200 for _, p, _ in achados),
        }
        saida[a] = {"risco": n, "motivo": motivo, "disponivel": disponivel}
    return saida
