"""Textos do Telegram em PT-BR. Sem acesso à rede, ao radar ou a credenciais."""
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite
import re
import unicodedata
from zoneinfo import ZoneInfo

_SP = ZoneInfo("America/Sao_Paulo")
_CRIPTO = {"BTC", "ETH"}
_TITULOS = {
    "PLANO": "🟡 AGUARDE A CONFIRMAÇÃO",
    "ENTRADA": "🟢 COMPRA SIMULADA",
    "STOP": "🛡 NOVO STOP",
    "SAIDA": "🏁 VENDA SIMULADA",
    "CANCELADO": "⚪ PLANO CANCELADO",
    "FALHA": "⚠️ POSIÇÃO SEM MONITORAMENTO CONFIÁVEL",
}
_CANCELAMENTOS = {
    "prazo": "O prazo terminou.",
    "stop": "O preço atingiu o limite de proteção antes da compra.",
    "risco": "O filtro de risco bloqueou a entrada.",
    "preco acima do limite": "O preço ultrapassou o teto de compra.",
    "capital": "O dinheiro disponível ou o limite de risco foi insuficiente.",
    "pausa": "As entradas foram pausadas.",
    "fora do pregao": "A janela de negociação terminou.",
    "confirmacao perdida": "O sinal perdeu força antes da compra.",
}
_SAIDAS = {"stop": "stop", "alvo": "alvo", "prazo": "fim do prazo"}
_ESTRATEGIAS = {
    "alta gradual": "Alta gradual", "retomada": "Retomada",
    "continuacao": "Continuação",
    "tendencia": "Tendência", "rompimento": "Rompimento",
    "pullback": "Recuo em tendência", "reversao": "Reversão",
    "legado": "Carteira anterior", "legada": "Carteira anterior",
}
_REGIMES = {
    "queda": "queda", "alta gradual": "alta gradual", "compressao": "compressão",
    "volatilidade alta": "volatilidade alta", "tendencia": "tendência",
    "alta": "alta", "baixa": "baixa", "lateral": "lateral",
    "baixa volatilidade": "baixa volatilidade",
}


def _chave(texto):
    normal = unicodedata.normalize("NFKD", str(texto or "").lower())
    return " ".join(normal.encode("ascii", "ignore").decode().replace("_", " ").split())


def _ativo(e):
    nome = str(e.get("ativo", "")).upper()
    return nome if re.fullmatch(r"[A-Z][A-Z0-9]{3}[0-9]{1,2}|BTC|ETH", nome) else "Ativo"


def _numero(valor, casas=2):
    n = Decimal(str(valor)).quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)
    return f"{n:,.{casas}f}".translate(str.maketrans(".,", ",."))


def _valido(v):
    return isinstance(v, (int, float, Decimal)) and isfinite(v)


def _reais(valor):
    if not _valido(valor):
        return "indisponível"
    sinal = "−" if valor < 0 else ""
    return sinal + "R$ " + _numero(abs(valor))


def _quando(unix):
    if not _valido(unix) or unix <= 0:
        return "sem horário"
    return datetime.fromtimestamp(unix, _SP).strftime("%d/%m %H:%M")


def _estrategia(e):
    return _ESTRATEGIAS.get(_chave(e.get("estrategia")), "Estratégia sem classificação")


def evento(e):
    """Aceita apenas eventos de posição ou plano. Nunca repassa texto livre."""
    tipo = e["tipo"]
    if tipo not in _TITULOS:
        raise ValueError("Evento fora da lista permitida")
    ativo = _ativo(e)
    linhas = [f"{_TITULOS[tipo]} • {ativo}", f"SIMULAÇÃO • {_quando(e.get('hora'))} BRT"]
    p, stop, alvo = (e.get(k) for k in ("preco", "stop", "alvo"))
    motivo = _chave(e.get("motivo"))
    if tipo == "FALHA":
        linhas.extend(["Confira a cotação na corretora. O robô pode perder o momento da saída.",
                       f"Últimos níveis • Stop {_reais(stop)} | Alvo {_reais(alvo)}"])
        return "\n".join(linhas)
    if tipo == "CANCELADO":
        linhas.extend([_CANCELAMENTOS.get(motivo, "A condição deixou de valer."),
                       "Descarte o gatilho anterior. Nenhuma compra simulada neste plano."])
        return "\n".join(linhas)
    if tipo == "PLANO":
        linhas.append(f"Preço observado {_reais(p)}")
        faixa = f"Gatilho {_reais(e.get('gatilho'))}"
        if _valido(e.get("limite")):
            faixa += f" | Teto {_reais(e['limite'])}"
        linhas.extend([faixa, f"Válido até {_quando(e.get('validade'))} BRT.",
                       "Aguarde o aviso de compra simulada. Tocar o gatilho sozinho não confirma a entrada."])
    elif tipo == "ENTRADA":
        entrada = e.get("entrada", p)
        linhas.append(f"Entrada {_reais(entrada)}")
        if _valido(e.get("qtd")) and _valido(entrada):
            qtd = _numero(e["qtd"], 8).rstrip("0").rstrip(",")
            linhas.append(f"Quantidade {qtd} {ativo} • Valor bruto {_reais(e['qtd']*entrada)}")
        if all(_valido(v) for v in (entrada, stop, alvo)) and entrada > 0:
            linhas.append(f"Até o stop {_numero((stop/entrada-1)*100)}% | Até o alvo {_numero((alvo/entrada-1)*100)}% (bruto)")
        linhas.append("Acompanhe o stop e o alvo. Nenhuma ordem foi enviada.")
    elif tipo == "STOP":
        linhas.extend([f"Preço observado {_reais(p)}",
                       "Substitua o stop anterior pelo novo na simulação. A posição segue aberta."])
    elif tipo == "SAIDA":
        linhas.extend([f"Encerrada por {_SAIDAS.get(motivo, 'regra de saída')}.",
                       f"Entrada {_reais(e.get('entrada'))} → Saída {_reais(p)}"])
        texto = "Líquido estimado " + _reais(e.get("liquido"))
        if _valido(e.get("retorno")):
            texto += f" ({_numero(e['retorno'])}%)"
        linhas.append(texto)
        if motivo == "stop" and _valido(p) and _valido(stop) and p < stop:
            linhas.append(f"Saída {_reais(stop-p)} por unidade abaixo do stop de {_reais(stop)}.")
        linhas.append("Posição encerrada. Desconsidere o stop anterior.")
    if tipo in ("PLANO", "ENTRADA", "STOP"):
        linhas.append(f"Stop {_reais(stop)} | Alvo {_reais(alvo)}")
        linhas.append("Saída no preço observado, sem garantia no stop.")
    regime = _REGIMES.get(_chave(e.get("regime")))
    if _chave(e.get("estrategia")) in _ESTRATEGIAS:
        linhas.append(_estrategia(e) + (f" • Regime de mercado {regime}" if regime and regime != _chave(e.get("estrategia")) else ""))
    if e.get("cotacao"):
        linhas.append(f"Cotação de {_quando(e['cotacao'])} BRT")
    if e.get("gap"):
        linhas.append("⚠ Houve uma lacuna de monitoramento. Movimentos podem ter passado despercebidos.")
    return "\n".join(linhas)


def _bloco(nome, eventos, abertas):
    grupos = Counter(e["tipo"] for e in eventos)
    saidas = [e for e in eventos if e["tipo"] == "SAIDA" and _valido(e.get("liquido"))]
    n = len(saidas)
    linhas = [f"{nome} • Entradas {grupos['ENTRADA']} | Saídas {grupos['SAIDA']} | Abertas agora {abertas}",
              f"Planos {grupos['PLANO']} | Cancelamentos {grupos['CANCELADO']} | Ajustes de stop {grupos['STOP']}"]
    if grupos["SAIDA"] > n:
        linhas.append(f"⚠ Saídas excluídas por valor inválido • {grupos['SAIDA']-n}")
    if not n:
        return linhas + ["Sem encerramentos avaliáveis. Acerto e saldo indisponíveis."]
    ganhos = [e for e in saidas if e["liquido"] > 0]
    perdas = [e for e in saidas if e["liquido"] < 0]
    saldo = sum(e["liquido"] for e in saidas)
    linhas.extend([f"Líquido estimado {_reais(saldo)} | Média {_reais(saldo/n)}",
                   f"Acerto {_numero(100*len(ganhos)/n, 1)}% • Ganhos {len(ganhos)} | Perdas {len(perdas)} | Empates {n-len(ganhos)-len(perdas)}"])
    motivos = Counter(_chave(e.get("motivo")) for e in saidas)
    linhas.append(f"Saídas • Alvo {motivos['alvo']} | Stop {motivos['stop']} | Prazo {motivos['prazo']}")
    abaixo = [e for e in saidas if _chave(e.get("motivo")) == "stop" and
              _valido(e.get("stop")) and _valido(e.get("preco")) and e["preco"] < e["stop"]]
    if abaixo:
        linhas.append(f"{len(abaixo)} saída(s) abaixo do stop. Confira o atraso e os intervalos de coleta.")
    baixa = [e for e in saidas if _chave(e.get("estrategia")) == "alta gradual"]
    if baixa:
        linhas.append(f"Alta gradual • {sum(e['liquido']>0 for e in baixa)}/{len(baixa)} com lucro, saldo {_reais(sum(e['liquido'] for e in baixa))}.")
    for grupo, func, rotulo in [(ganhos, max, "Maior ganho"), (perdas, min, "Maior perda")]:
        if grupo:
            e = func(grupo, key=lambda registro: registro["liquido"])
            razao = _SAIDAS.get(_chave(e.get("motivo")), "outra saída")
            linhas.append(f"{rotulo} • {_ativo(e)} {_reais(e['liquido'])} ({razao})")
    estrategias = defaultdict(list)
    for e in saidas:
        estrategias[_estrategia(e)].append(e["liquido"])
    ranking = sorted((sum(valores), nome, len(valores)) for nome, valores in estrategias.items())
    for idx, sinal in [(-1, 1), (0, -1)]:
        total, estrategia, tamanho = ranking[idx]
        if sinal*total > 0:
            linhas.append(f"{estrategia} • {_reais(total)} em {tamanho} {'saída' if tamanho == 1 else 'saídas'}")
    if any(e.get("gap") for e in saidas):
        linhas.append("⚠ Há saídas após lacunas de observação.")
    return linhas


def relatorio(nome, inicio, fim, eventos, abertas, metricas):
    """Datas inclusivas em São Paulo. Recebe somente eventos do intervalo indicado."""
    if nome not in ("Semanal", "Mensal"):
        raise ValueError("Período inválido")
    linhas = [f"📊 {nome.upper()} • SIMULAÇÃO", f"{inicio:%d/%m/%Y} a {fim:%d/%m/%Y} • BRT"]
    if metricas.get("parcial"):
        linhas.append("⚠ Período incompleto. Os números cobrem apenas os registros disponíveis.")
    for titulo, cripto in [("AÇÕES B3", False), ("CRIPTO", True)]:
        grupo = [e for e in eventos if (_ativo(e) in _CRIPTO) == cripto]
        qtd = sum((_ativo(e) in _CRIPTO) == cripto for e in abertas)
        linhas.extend([""] + _bloco(titulo, grupo, qtd))
    ciclos, lacunas, falhas, bloqueios = [int(metricas.get(k, 0)) for k in ("ciclos", "lacunas", "falhas", "bloqueios")]
    linhas.extend(["", f"Ciclos {ciclos} | Lacunas {lacunas} | Falhas {falhas} | Bloqueios {bloqueios}",
                   "Acerto = saídas com lucro entre as avaliadas. Só entram resultados encerrados no período, após custos estimados."])
    if lacunas or falhas or not ciclos:
        linhas.append("Revise as falhas e os intervalos sem dados antes de comparar estratégias.")
    linhas.append("Poucas operações podem distorcer o resultado. Nenhuma ordem real.")
    return "\n".join(linhas)
