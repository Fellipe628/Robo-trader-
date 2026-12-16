# ==========================================
# ROBÔ TRADER — GitHub Actions (v12 - SIMULAÇÃO)
# Foco: Swing Trade em BTC/ETH + Ações
# Filtros: Volume, SMA200, Correlação BTC->ETH
# ==========================================
import os
import time
import requests
import pandas as pd
from inteligencia_v16 import avaliar, auditar
from pesquisa_v17 import run as pesquisa_v17
import json
from datetime import datetime, timezone, timedelta

# --- Configurações gerais ---
PASTA         = "."
PASTA_MODELOS = f"{PASTA}/modelos_lstm_v12"
ARQUIVO       = f"{PASTA}/portfolio_v12.csv"
ARQUIVO_LOG   = f"{PASTA}/historico_sinais_v12.csv"
ARQUIVO_COOLDOWN = f"{PASTA}/cooldowns_v12.csv"
ARQUIVO_CIRCUIT = f"{PASTA}/circuit_breaker_v12.json"
ARQUIVO_STOPS_PEND = f"{PASTA}/stops_pendentes_v12.csv"
ARQUIVO_REVERSOES_PEND = f"{PASTA}/reversoes_pendentes_v12.csv"
ARQUIVO_TG_STATE = f"{PASTA}/telegram_state_v12.json"
COOLDOWN_HORAS   = 6

# --- Circuit Breaker ---
STOPS_24H_CAUTELOSO    = 2
STOPS_24H_DEFENSIVO    = 3
PAUSA_DEFENSIVO_HORAS  = 12
JANELA_STOPS_HORAS     = 24

# --- Regras específicas de Cripto ---
CRIPTO_TEMPO_MIN_REVERSAO_H = 6

# --- Horário de mercado B3 ---
B3_HORA_ABERTURA = 9.5
B3_HORA_FECHAMENTO = 18.0

# --- Telegram ---
TELEGRAM_TOKEN   = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
_tg_ok = bool(TELEGRAM_TOKEN and TELEGRAM_CHAT_ID)

# --- Modo de execução ---
TREINAR_LSTM = os.environ.get("TREINAR_LSTM", "false").lower() == "true"

# --- Watchlists (v11: Apenas BTC e ETH) ---
CRIPTO_WATCHLIST = ["BTC", "ETH"]
ACOES_WATCHLIST = {
    "PETR4":  "PETR4.SA",
    "VALE3":  "VALE3.SA",
    "ITUB4":  "ITUB4.SA",
    "BBAS3":  "BBAS3.SA",
    "WEGE3":  "WEGE3.SA",
    "ITSA4":  "ITSA4.SA",
    "BBDC4":  "BBDC4.SA",
    "B3SA3":  "B3SA3.SA",
    "PRIO3":  "PRIO3.SA",
    "ABEV3":  "ABEV3.SA",
}

CRIPTO_YF = {
    "BTC": "BTC-USD",
    "ETH": "ETH-USD",
}

MACRO_TICKERS = {
    "Dolar":  "USDBRL=X",
    "SP500":  "^GSPC",
    "Ibov":   "^BVSP",
    "VIX":    "^VIX",
    "DXY":    "DX-Y.NYB",
}

# ==========================================
# BLOQUEIO INTELIGENTE (v11: desativado para cripto por enquanto)
# ==========================================
ATIVOS_BLOQUEADOS = []
BLOQUEIO_OVERRIDE_SCORE_MIN  = 7
BLOQUEIO_OVERRIDE_LSTM_MIN   = 3.0
BLOQUEIO_OVERRIDE_MTF        = 2
BLOQUEIO_OVERRIDE_RSI_MIN    = 40
BLOQUEIO_OVERRIDE_RSI_MAX    = 60

# ==========================================
# SCORE MÍNIMO ADAPTATIVO (v11: Cripto exige 6)
# ==========================================
SCORE_MIN_ACAO   = 4
SCORE_MIN_CRIPTO = 6

# ==========================================
# LSTM OBRIGATÓRIO PARA CRIPTO
# ==========================================
LSTM_MIN_CRIPTO = 0.0

# --- Parâmetros de trading ---
# Simulação isolada: os dados antigos não são misturados aos novos.
CAPITAL_INICIAL = 500.0
VALOR_POR_TRADE = 50.0
KELLY_CAPITAL   = CAPITAL_INICIAL
KELLY_FRACTION  = 0.25
KELLY_MIN_PROB  = 0.50
KELLY_MIN_VALOR = 10.0
KELLY_MAX_VALOR = 50.0
MAX_POSICOES    = 3
RISCO_MAXIMO_POR_OPERACAO_PCT = 0.01
# Não usar probabilidades Kelly inventadas a partir do score.
# LSTM antigo não é carregado; os modelos v12 precisam ser treinados novamente.


# --- VaR ---
VAR_CONFIANCA     = 0.95
VAR_LIMITE_PCT    = 0.03
VAR_JANELA_DIAS   = 30

# --- Correlação ---
CORR_LIMITE       = 0.70
CORR_JANELA_DIAS  = 60

# --- Perfis (v11: ATR maior para cripto) ---
PERFIS = {
    "conservador": {
        "distancia_trailing": 3.0,
        "trailing_ativa_em":  5.0,
        "mult_alvo":          2.0,
        "mult_stop":          1.0,
        "alvo_parcial":       False,
        "trailing_atr_mult_acao":   1.0,
        "trailing_atr_mult_cripto": 2.5,
        "trailing_min_pct":         0.015,
        "trailing_max_pct":         0.035,
    },
    "equilibrado": {
        "distancia_trailing": 5.0,
        "trailing_ativa_em":  2.0,
        "mult_alvo":          3.0,
        "mult_stop":          1.5,
        "alvo_parcial":       False,
        "trailing_atr_mult_acao":   1.5,
        "trailing_atr_mult_cripto": 3.0,  # Aumentado de 2.5 para 3.0
        "trailing_min_pct":         0.015,
        "trailing_max_pct":         0.040,
    },
    "agressivo": {
        "distancia_trailing": 8.0,
        "trailing_ativa_em":  0.0,
        "mult_alvo":          5.0,
        "mult_stop":          2.0,
        "alvo_parcial":       True,
        "trailing_atr_mult_acao":   2.0,
        "trailing_atr_mult_cripto": 4.0,
        "trailing_min_pct":         0.020,
        "trailing_max_pct":         0.060,
    },
}
PERFIL_ATIVO = "equilibrado"

# --- LSTM ---
JANELA           = 60
EPOCAS           = 50
BATCH            = 32
PROPORCAO_TREINO = 0.8

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

os.makedirs(PASTA_MODELOS, exist_ok=True)


# ==========================================
# UTILITÁRIOS
# ==========================================
def _precisao(preco):
    if preco >= 10:
        return 2
    elif preco >= 1:
        return 3
    else:
        return 4


def _cotacao_usdbrl():
    """Cotação de referência para transformar preços BTC/ETH USD em BRL."""
    df = _baixar_yahoo("USDBRL=X", periodo="5d", intervalo="1d")
    if df is None or df.empty:
        return None
    valor = float(df["close"].iloc[-1])
    return valor if np.isfinite(valor) and valor > 0 else None


def _capital_comprometido():
    df = carregar_portfolio()
    abertas = df[df["Status"] == "ABERTO"]
    if abertas.empty:
        return 0.0
    return sum(float(p["Preco_Compra"]) * float(p["Qtd_Restante"])
               for _, p in abertas.iterrows())


def _saldo_disponivel():
    df = carregar_portfolio()
    fechadas = df[df["Status"] == "FECHADO"]
    resultado = pd.to_numeric(fechadas["Lucro_R$"], errors="coerce").fillna(0).sum()
    return max(0.0, CAPITAL_INICIAL + float(resultado) - _capital_comprometido())


def _agora_brt():
    return datetime.now(timezone.utc) - timedelta(hours=3)


def _dentro_horario_mercado():
    agora = _agora_brt()
    if agora.weekday() >= 5:
        return False
    hora_decimal = agora.hour + agora.minute / 60
    return B3_HORA_ABERTURA <= hora_decimal <= B3_HORA_FECHAMENTO


def _e_cripto(ativo):
    return ativo in CRIPTO_WATCHLIST


def _ativo_bloqueado(ativo):
    return ativo in ATIVOS_BLOQUEADOS


# ==========================================
# PORTFÓLIO
# ==========================================
def _df_vazio():
    return pd.DataFrame({
        "ID":            pd.Series(dtype="int64"),
        "Ativo":         pd.Series(dtype="object"),
        "Tipo":          pd.Series(dtype="object"),
        "Data_Compra":   pd.Series(dtype="object"),
        "Preco_Compra":  pd.Series(dtype="float64"),
        "Qtd":           pd.Series(dtype="float64"),
        "Qtd_Restante":  pd.Series(dtype="float64"),
        "Data_Venda":    pd.Series(dtype="object"),
        "Preco_Venda":   pd.Series(dtype="float64"),
        "Lucro_R$":      pd.Series(dtype="float64"),
        "Lucro_%":       pd.Series(dtype="float64"),
        "Status":        pd.Series(dtype="object"),
        "Alvo":          pd.Series(dtype="float64"),
        "Stop_Inicial":  pd.Series(dtype="float64"),
        "Stop_Atual":    pd.Series(dtype="float64"),
        "Perfil":        pd.Series(dtype="object"),
        "Motivo":        pd.Series(dtype="object"),
    })


def _deduplicar_portfolio(df):
    if df.empty:
        return df
    abertos = df[df["Status"] == "ABERTO"].copy()
    fechados = df[df["Status"] != "ABERTO"].copy()
    if not abertos.empty:
        abertos = abertos.sort_values("ID", ascending=False)
        abertos = abertos.drop_duplicates(subset=["Ativo"], keep="first")
    resultado = pd.concat([fechados, abertos], ignore_index=True)
    resultado = resultado.sort_values("ID").reset_index(drop=True)
    return resultado


def carregar_portfolio():
    if os.path.exists(ARQUIVO):
        try:
            df = pd.read_csv(ARQUIVO)
        except Exception:
            return _df_vazio()
        for c in ["Qtd_Restante", "Stop_Inicial", "Stop_Atual", "Perfil", "Motivo"]:
            if c not in df.columns:
                df[c] = None
        if "Stop" in df.columns:
            df["Stop_Inicial"] = df["Stop_Inicial"].fillna(df["Stop"])
            df["Stop_Atual"]   = df["Stop_Atual"].fillna(df["Stop"])
        for c in ["Ativo", "Tipo", "Data_Compra", "Data_Venda", "Status", "Perfil", "Motivo"]:
            if c in df.columns:
                df[c] = df[c].astype(object)
        df = _deduplicar_portfolio(df)
        return df
    return _df_vazio()


def salvar_portfolio(df):
    df.to_csv(ARQUIVO, index=False)


def registrar_compra(ativo, tipo, preco, qtd, alvo, stop, perfil="equilibrado"):
    df = carregar_portfolio()
    if not df[(df["Ativo"] == ativo) & (df["Status"] == "ABERTO")].empty:
        print(f"⚠️ {ativo} já está aberto.")
        return None
    novo_id = int(df["ID"].max() + 1) if not df.empty else 1
    casas = _precisao(preco)
    nova = pd.DataFrame([{
        "ID": novo_id, "Ativo": ativo, "Tipo": tipo,
        "Data_Compra": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "Preco_Compra": preco, "Qtd": qtd, "Qtd_Restante": qtd,
        "Data_Venda": None, "Preco_Venda": None,
        "Lucro_R$": None, "Lucro_%": None,
        "Status": "ABERTO", "Alvo": alvo,
        "Stop_Inicial": stop, "Stop_Atual": stop,
        "Perfil": perfil, "Motivo": None,
    }])
    df = pd.concat([df, nova], ignore_index=True)
    salvar_portfolio(df)
    print(f"✅ Compra: {ativo} @ {preco:.{casas}f} | Perfil: {perfil}")
    return nova


def calcular_trailing_por_atr(preco_atual, atr, tipo, perfil="equilibrado"):
    cfg = PERFIS[perfil]
    if tipo == "Cripto":
        mult = cfg["trailing_atr_mult_cripto"]
    else:
        mult = cfg["trailing_atr_mult_acao"]

    if atr <= 0 or preco_atual <= 0:
        return cfg["trailing_min_pct"]

    dist = (atr * mult) / preco_atual
    dist = max(cfg["trailing_min_pct"], min(cfg["trailing_max_pct"], dist))
    return dist


def atualizar_trailing(ativo, preco_atual, distancia_pct):
    df = carregar_portfolio()
    mask = (df["Ativo"] == ativo) & (df["Status"] == "ABERTO")
    if df[mask].empty:
        return None
    idx = df[mask].index[0]
    stop_atual = float(df.at[idx, "Stop_Atual"] or 0)
    novo_stop = preco_atual * (1 - distancia_pct / 100)
    casas = _precisao(preco_atual)
    if round(novo_stop, casas) > round(stop_atual, casas):
        df.at[idx, "Stop_Atual"] = round(novo_stop, casas)
        salvar_portfolio(df)
        return round(novo_stop, casas)
    return round(stop_atual, casas)


def registrar_venda(ativo, preco_venda, motivo="", parcial=False, pct_parcial=0.5):
    df = carregar_portfolio()
    mask = (df["Ativo"] == ativo) & (df["Status"] == "ABERTO")
    if df[mask].empty:
        print(f"⚠️ Sem posição aberta de {ativo}.")
        return None

    idx = df[mask].index[0]
    pc = float(df.at[idx, "Preco_Compra"])
    qtd_restante_raw = df.at[idx, "Qtd_Restante"]
    if pd.isna(qtd_restante_raw):
        qtd_restante_raw = df.at[idx, "Qtd"]
    qtd_restante = float(qtd_restante_raw) if pd.notna(qtd_restante_raw) else 0

    casas = _precisao(preco_venda)

    if parcial:
        qtd_vendida = qtd_restante * pct_parcial
        qtd_nova = qtd_restante - qtd_vendida
        lucro_rs = (preco_venda - pc) * qtd_vendida
        lucro_pct = ((preco_venda / pc) - 1) * 100
        df.at[idx, "Qtd_Restante"] = round(qtd_nova, 6)
        salvar_portfolio(df)
        print(f"✅ Venda PARCIAL: {ativo} @ {preco_venda:.{casas}f} ({int(pct_parcial*100)}%) | "
              f"Lucro: R$ {lucro_rs:.2f} ({lucro_pct:+.2f}%)")
        return {"ativo": ativo, "preco_compra": pc, "preco_venda": preco_venda,
                "lucro_rs": lucro_rs, "lucro_pct": lucro_pct,
                "parcial": True, "restante": qtd_nova}
    else:
        lucro_rs = (preco_venda - pc) * qtd_restante
        lucro_pct = ((preco_venda / pc) - 1) * 100
        df.at[idx, "Data_Venda"]   = datetime.now().strftime("%Y-%m-%d %H:%M")
        df.at[idx, "Preco_Venda"]  = preco_venda
        df.at[idx, "Lucro_R$"]     = round(lucro_rs, 2)
        df.at[idx, "Lucro_%"]      = round(lucro_pct, 2)
        df.at[idx, "Qtd_Restante"] = 0
        df.at[idx, "Status"]       = "FECHADO"
        df.at[idx, "Motivo"]       = motivo
        salvar_portfolio(df)
        print(f"✅ Venda TOTAL: {ativo} @ {preco_venda:.{casas}f} | "
              f"Lucro: R$ {lucro_rs:.2f} ({lucro_pct:+.2f}%) | {motivo}")
        return {"ativo": ativo, "preco_compra": pc, "preco_venda": preco_venda,
                "lucro_rs": lucro_rs, "lucro_pct": lucro_pct,
                "parcial": False, "motivo": motivo}


def resumo_portfolio():
    df = carregar_portfolio()
    if df.empty:
        print("Portfólio vazio.")
        return
    abertas  = df[df["Status"] == "ABERTO"]
    fechadas = df[df["Status"] == "FECHADO"]
    ganhos   = fechadas[fechadas["Lucro_R$"] > 0] if not fechadas.empty else fechadas
    total    = fechadas["Lucro_R$"].sum() if not fechadas.empty else 0
    win      = (len(ganhos) / len(fechadas) * 100) if len(fechadas) else 0

    print("="*50)
    print("📊 RESUMO DO PORTFÓLIO")
    print("-"*50)
    print(f"Abertas  : {len(abertas)}")
    print(f"Fechadas : {len(fechadas)}")
    print(f"Acerto   : {win:.1f}%")
    print(f"Lucro    : R$ {total:.2f}")
    print("="*50)


# ==========================================
# V13 — AUDITORIA OBSERVACIONAL DE SINAIS
# Não muda entradas, saídas ou tamanho das posições.
# Avalia cada sinal somente quando houver observação posterior.
# ==========================================
def _avaliar_historico_sinais(df):
    return auditar(df) if not df.empty else df


def _resumo_auditoria_sinais(df):
    print("\n📐 AUDITORIA V16 — SINAIS OBSERVADOS (não é backtest)")
    for horas in (4, 24):
        col = f"Acerto_direcional_{horas}h"
        if col not in df.columns:
            continue
        validos = pd.to_numeric(df[col], errors="coerce").dropna()
        if validos.empty:
            print(f"   {horas}h: ainda sem amostra avaliada")
        else:
            print(f"   {horas}h: {len(validos)} sinais avaliados | acerto direcional {validos.mean()*100:.1f}%")
    for horas in (4, 24):
        valores = df.get(f"LSTM_acerto_{horas}h", pd.Series(dtype=float)).dropna()
        if len(valores): print(f"   LSTM {horas}h: {len(valores)} observações | {valores.mean()*100:.1f}% direção")
    print("   ⚠️ Retornos sem taxas/slippage; tolerância máxima de 60 minutos após o horizonte.")


def salvar_analise(tabela):
    linhas = []
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    for _, row in tabela.iterrows():
        linhas.append({
            "DataHora":        agora,
            "DataHora_UTC": agora,
            "Ativo":           row["Ativo"],
            "Preco":           row["Preço"],
            "RSI":             row["RSI"],
            "Score":           row["Score"],
            "Veredito":        row["Veredito"],
            "LSTM_variacao":   row.get("LSTM_variacao"),
            "LSTM_tendencia":  row.get("LSTM_tendencia"),
            "Macro_Score":     row.get("Macro_Score"),
            "MTF":             row.get("MTF"),
            "Motivos":         row["Motivos"],
        })
    df_novo = pd.DataFrame(linhas)
    if os.path.exists(ARQUIVO_LOG):
        try:
            df_antigo = pd.read_csv(ARQUIVO_LOG)
            df_final  = pd.concat([df_antigo, df_novo], ignore_index=True)
            if len(df_final) > 30000:
                df_final = df_final.tail(30000)
        except Exception:
            df_final = df_novo
    else:
        df_final = df_novo
    df_final = _avaliar_historico_sinais(df_final.reset_index(drop=True))
    df_final.to_csv(ARQUIVO_LOG, index=False)
    _resumo_auditoria_sinais(df_final)

# ==========================================
# COOLDOWN
# ==========================================
def _carregar_cooldowns():
    if os.path.exists(ARQUIVO_COOLDOWN):
        try:
            df = pd.read_csv(ARQUIVO_COOLDOWN)
            df["Cooldown_Ate"] = pd.to_datetime(df["Cooldown_Ate"], errors="coerce")
            return df
        except Exception:
            pass
    return pd.DataFrame(columns=["Ativo", "Cooldown_Ate", "Motivo"])


def _salvar_cooldowns(df):
    df.to_csv(ARQUIVO_COOLDOWN, index=False)


def registrar_cooldown(ativo, motivo="Stop"):
    df = _carregar_cooldowns()
    df = df[df["Ativo"] != ativo]
    nova = pd.DataFrame([{
        "Ativo":        ativo,
        "Cooldown_Ate": datetime.now() + pd.Timedelta(hours=COOLDOWN_HORAS),
        "Motivo":       motivo,
    }])
    df = pd.concat([df, nova], ignore_index=True)
    _salvar_cooldowns(df)
    print(f"   ⏸️ Cooldown: {ativo} até "
          f"{(datetime.now() + pd.Timedelta(hours=COOLDOWN_HORAS)).strftime('%d/%m %H:%M')}")


def em_cooldown(ativo):
    df = _carregar_cooldowns()
    linha = df[df["Ativo"] == ativo]
    if linha.empty:
        return False
    ate = linha.iloc[0]["Cooldown_Ate"]
    if pd.isna(ate):
        return False
    return datetime.now() < ate

# ==========================================
# CIRCUIT BREAKER
# ==========================================
def _carregar_circuit_breaker():
    if os.path.exists(ARQUIVO_CIRCUIT):
        try:
            with open(ARQUIVO_CIRCUIT, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "stops_24h": 0,
        "stops_consecutivos": 0,
        "ultimo_stop": None,
        "estado": "normal",
        "atualizado_em": datetime.now().isoformat(),
    }


def _salvar_circuit_breaker(cb):
    cb["atualizado_em"] = datetime.now().isoformat()
    with open(ARQUIVO_CIRCUIT, "w") as f:
        json.dump(cb, f, indent=2)


def registrar_stop_no_circuit():
    cb = _carregar_circuit_breaker()
    agora = datetime.now()

    if cb["ultimo_stop"]:
        try:
            ultimo = datetime.fromisoformat(cb["ultimo_stop"])
            if (agora - ultimo).total_seconds() > JANELA_STOPS_HORAS * 3600:
                cb["stops_24h"] = 0
        except Exception:
            cb["stops_24h"] = 0

    cb["stops_24h"] += 1
    cb["stops_consecutivos"] += 1
    cb["ultimo_stop"] = agora.isoformat()

    if cb["stops_24h"] >= STOPS_24H_DEFENSIVO:
        cb["estado"] = "defensivo"
    elif cb["stops_24h"] >= STOPS_24H_CAUTELOSO:
        cb["estado"] = "cauteloso"
    else:
        cb["estado"] = "normal"

    _salvar_circuit_breaker(cb)
    print(f"   ⚠️ Circuit breaker: {cb['stops_24h']} stops em 24h → {cb['estado'].upper()}")
    return cb


def resetar_stops_consecutivos():
    cb = _carregar_circuit_breaker()
    cb["stops_consecutivos"] = 0
    _salvar_circuit_breaker(cb)


def verificar_circuit_breaker():
    cb = _carregar_circuit_breaker()
    agora = datetime.now()

    if cb["ultimo_stop"]:
        try:
            ultimo = datetime.fromisoformat(cb["ultimo_stop"])
            horas = (agora - ultimo).total_seconds() / 3600

            if horas > JANELA_STOPS_HORAS:
                cb["stops_24h"] = 0
                cb["estado"] = "normal"
                _salvar_circuit_breaker(cb)

            if cb["estado"] == "defensivo" and horas > PAUSA_DEFENSIVO_HORAS:
                cb["estado"] = "cauteloso"
                _salvar_circuit_breaker(cb)
        except Exception:
            pass

    estado = cb["estado"]
    if estado == "defensivo":
        return estado, 2, 0.5, True
    elif estado == "cauteloso":
        return estado, 1, 0.75, False
    else:
        return estado, 0, 1.0, False

# ==========================================
# STOPS PENDENTES
# ==========================================
def _carregar_stops_pendentes():
    if os.path.exists(ARQUIVO_STOPS_PEND):
        try:
            return pd.read_csv(ARQUIVO_STOPS_PEND)
        except Exception:
            pass
    return pd.DataFrame(columns=["Ativo", "Preco_Stop", "Data_Pendencia"])


def _salvar_stops_pendentes(df):
    df.to_csv(ARQUIVO_STOPS_PEND, index=False)


def registrar_stop_pendente(ativo, preco):
    df = _carregar_stops_pendentes()
    df = df[df["Ativo"] != ativo]
    nova = pd.DataFrame([{
        "Ativo": ativo,
        "Preco_Stop": preco,
        "Data_Pendencia": datetime.now().isoformat(),
    }])
    df = pd.concat([df, nova], ignore_index=True)
    _salvar_stops_pendentes(df)


def stop_esta_pendente(ativo):
    df = _carregar_stops_pendentes()
    return not df[df["Ativo"] == ativo].empty


def remover_stop_pendente(ativo):
    df = _carregar_stops_pendentes()
    df = df[df["Ativo"] != ativo]
    _salvar_stops_pendentes(df)

# ==========================================
# REVERSÕES PENDENTES
# ==========================================
def _carregar_reversoes_pendentes():
    if os.path.exists(ARQUIVO_REVERSOES_PEND):
        try:
            return pd.read_csv(ARQUIVO_REVERSOES_PEND)
        except Exception:
            pass
    return pd.DataFrame(columns=["Ativo", "Data_Pendencia"])


def _salvar_reversoes_pendentes(df):
    df.to_csv(ARQUIVO_REVERSOES_PEND, index=False)


def registrar_reversao_pendente(ativo):
    df = _carregar_reversoes_pendentes()
    df = df[df["Ativo"] != ativo]
    nova = pd.DataFrame([{
        "Ativo": ativo,
        "Data_Pendencia": datetime.now().isoformat(),
    }])
    df = pd.concat([df, nova], ignore_index=True)
    _salvar_reversoes_pendentes(df)


def reversao_esta_pendente(ativo):
    df = _carregar_reversoes_pendentes()
    return not df[df["Ativo"] == ativo].empty


def remover_reversao_pendente(ativo):
    df = _carregar_reversoes_pendentes()
    df = df[df["Ativo"] != ativo]
    _salvar_reversoes_pendentes(df)
    
# ==========================================
# COLETA DE DADOS
# ==========================================
def _baixar_yahoo(ticker, periodo="6mo", intervalo="1d"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    params = {
        "range": periodo,
        "interval": intervalo,
        "includePrePost": "false",
        "events": "div,split",
    }
    try:
        r = requests.get(url, params=params, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            print(f"⚠️ HTTP {r.status_code} para {ticker}")
            return None
        data = r.json()
        result = data.get("chart", {}).get("result", [])
        if not result:
            return None
        r0 = result[0]
        timestamps = r0.get("timestamp", [])
        quote = r0.get("indicators", {}).get("quote", [{}])[0]
        if not timestamps or not quote:
            return None
        df = pd.DataFrame({
            "data":   pd.to_datetime(timestamps, unit="s", utc=True),
            "open":   quote.get("open"),
            "high":   quote.get("high"),
            "low":    quote.get("low"),
            "close":  quote.get("close"),
            "volume": quote.get("volume"),
        })
        df = df.dropna(subset=["close"]).set_index("data").astype(float)
        return df
    except Exception as e:
        print(f"⚠️ Exceção em {ticker}: {e}")
        return None


def buscar_cripto(moeda="BTC", periodo="2mo", intervalo="4h"):
    # Mantendo 4h conforme combinado, mas com ATR ajustado
    ticker = CRIPTO_YF.get(moeda.upper())
    if not ticker:
        return None
    df = _baixar_yahoo(ticker, periodo, intervalo)
    if df is None or df.empty:
        return None
    # A cotação de referência é aproximada, não preço negociável intrabar.
    # Todos os campos OHLC passam a usar reais, inclusive ATR/stops.
    fx = _cotacao_usdbrl()
    if fx is None:
        print(f"⚠️ Sem USD/BRL para {moeda}; cripto não será operada.")
        return None
    df = df.copy()
    for coluna in ("open", "high", "low", "close"):
        df[coluna] = df[coluna] * fx
    return df


def buscar_acao(ticker="PETR4.SA", periodo="2y", intervalo="1d"):
    return _baixar_yahoo(ticker, periodo, intervalo)


def buscar_mtf(ativo, tipo="Ação"):
    if tipo == "Cripto":
        ticker = CRIPTO_YF.get(ativo.upper())
        if not ticker:
            return None
        df_maior = _baixar_yahoo(ticker, periodo="3mo", intervalo="1d")
        df_medio = _baixar_yahoo(ticker, periodo="1mo", intervalo="4h")
        df_menor = _baixar_yahoo(ticker, periodo="1mo", intervalo="1h")
    else:
        ticker = ACOES_WATCHLIST.get(ativo, f"{ativo}.SA")
        df_maior = _baixar_yahoo(ticker, periodo="6mo", intervalo="1d")
        df_medio = _baixar_yahoo(ticker, periodo="1mo", intervalo="1h")
        df_menor = _baixar_yahoo(ticker, periodo="5d",  intervalo="1h")
    return {"maior": df_maior, "medio": df_medio, "menor": df_menor}


def calcular_confluencia(dfs_mtf):
    if not dfs_mtf:
        return 0, "sem dados"
    sinais = []
    detalhes = []
    for nome, df in dfs_mtf.items():
        if df is None or df.empty or len(df) < 30:
            continue
        try:
            d = calcular_indicadores(df, coluna_preco="close")
            ultima = d.iloc[-1]
            if pd.isna(ultima["SMA_9"]) or pd.isna(ultima["SMA_21"]):
                continue
            if ultima["SMA_9"] > ultima["SMA_21"]:
                sinais.append(1)
                detalhes.append(f"{nome}:↑")
            else:
                sinais.append(-1)
                detalhes.append(f"{nome}:↓")
        except Exception:
            continue
    if len(sinais) < 2:
        return 0, "dados insuficientes"
    positivos = sum(1 for s in sinais if s > 0)
    negativos = sum(1 for s in sinais if s < 0)
    total = len(sinais)
    if positivos >= 2 and positivos > negativos:
        return 1, f"ALTA ({positivos}/{total}) [{' '.join(detalhes)}]"
    elif negativos >= 2 and negativos > positivos:
        return -1, f"BAIXA ({negativos}/{total}) [{' '.join(detalhes)}]"
    else:
        return 0, f"neutro [{' '.join(detalhes)}]"


def buscar_macro():
    macro = {}
    for nome, ticker in MACRO_TICKERS.items():
        print(f"   🌍 {nome}")
        df = _baixar_yahoo(ticker, periodo="3mo", intervalo="1d")
        macro[nome] = df
        time.sleep(0.3)
    return macro


def calcular_contexto_macro(macro_dfs):
    contexto = {"score": 0, "resumo": [], "detalhes": {}}
    if not macro_dfs:
        return contexto

    # --- Dólar ---
    dolar = macro_dfs.get("Dolar")
    if dolar is not None and len(dolar) >= 10:
        var_5d = (float(dolar["close"].iloc[-1]) / float(dolar["close"].iloc[-6]) - 1) * 100
        contexto["detalhes"]["Dolar"] = round(var_5d, 2)
        if var_5d > 2.0:
            contexto["score"] -= 2
            contexto["resumo"].append(f"Dólar +{var_5d:.1f}% (ruim p/ ações)")
        elif var_5d > 1.0:
            contexto["score"] -= 1
            contexto["resumo"].append(f"Dólar +{var_5d:.1f}%")
        elif var_5d < -2.0:
            contexto["score"] += 2
            contexto["resumo"].append(f"Dólar {var_5d:.1f}% (bom p/ ações)")
        elif var_5d < -1.0:
            contexto["score"] += 1
            contexto["resumo"].append(f"Dólar {var_5d:.1f}%")

    # --- S&P 500 ---
    sp = macro_dfs.get("SP500")
    if sp is not None and len(sp) >= 6:
        var_5d = (float(sp["close"].iloc[-1]) / float(sp["close"].iloc[-6]) - 1) * 100
        contexto["detalhes"]["SP500"] = round(var_5d, 2)
        if var_5d < -3.0:
            contexto["score"] -= 2
            contexto["resumo"].append(f"S&P {var_5d:.1f}% (cautela global)")
        elif var_5d < -1.5:
            contexto["score"] -= 1
            contexto["resumo"].append(f"S&P {var_5d:.1f}%")
        elif var_5d > 3.0:
            contexto["score"] += 2
            contexto["resumo"].append(f"S&P +{var_5d:.1f}% (bom humor)")
        elif var_5d > 1.5:
            contexto["score"] += 1
            contexto["resumo"].append(f"S&P +{var_5d:.1f}%")

    # --- Ibovespa ---
    ibov = macro_dfs.get("Ibov")
    if ibov is not None and len(ibov) >= 6:
        var_5d = (float(ibov["close"].iloc[-1]) / float(ibov["close"].iloc[-6]) - 1) * 100
        contexto["detalhes"]["Ibov"] = round(var_5d, 2)
        if var_5d < -3.0:
            contexto["score"] -= 1
            contexto["resumo"].append(f"Ibov {var_5d:.1f}%")
        elif var_5d > 3.0:
            contexto["score"] += 1
            contexto["resumo"].append(f"Ibov +{var_5d:.1f}%")

    # --- VIX ---
    vix = macro_dfs.get("VIX")
    if vix is not None and len(vix) >= 5:
        valor_vix = float(vix["close"].iloc[-1])
        contexto["detalhes"]["VIX"] = round(valor_vix, 2)
        if valor_vix >= 35.0:
            contexto["score"] -= 3
            contexto["resumo"].append(f"VIX {valor_vix:.1f} (pânico)")
        elif valor_vix >= 25.0:
            contexto["score"] -= 2
            contexto["resumo"].append(f"VIX {valor_vix:.1f} (medo)")
        elif valor_vix >= 20.0:
            contexto["score"] -= 1
            contexto["resumo"].append(f"VIX {valor_vix:.1f} (cautela)")
        elif valor_vix < 15.0:
            contexto["score"] += 1
            contexto["resumo"].append(f"VIX {valor_vix:.1f} (calmo)")

    # --- DXY ---
    dxy = macro_dfs.get("DXY")
    if dxy is not None and len(dxy) >= 6:
        var_5d = (float(dxy["close"].iloc[-1]) / float(dxy["close"].iloc[-6]) - 1) * 100
        contexto["detalhes"]["DXY"] = round(var_5d, 2)
        if var_5d > 1.5:
            contexto["score"] -= 2
            contexto["resumo"].append(f"DXY +{var_5d:.1f}% (risk-off)")
        elif var_5d > 0.7:
            contexto["score"] -= 1
            contexto["resumo"].append(f"DXY +{var_5d:.1f}%")
        elif var_5d < -1.5:
            contexto["score"] += 2
            contexto["resumo"].append(f"DXY {var_5d:.1f}% (risk-on)")
        elif var_5d < -0.7:
            contexto["score"] += 1
            contexto["resumo"].append(f"DXY {var_5d:.1f}%")

    contexto["score"] = max(-8, min(8, contexto["score"]))
    return contexto


# ==========================================
# INDICADORES (v11: Adicionado SMA_200 e Volume)
# ==========================================
def calcular_indicadores(df, coluna_preco="close"):
    d = df.copy()
    preco = d[coluna_preco]

    d["SMA_9"]  = preco.rolling(9).mean()
    d["SMA_21"] = preco.rolling(21).mean()
    d["SMA_50"] = preco.rolling(50).mean()
    d["SMA_200"] = preco.rolling(200).mean() # NOVO v11
    d["SMA_50_slope"] = d["SMA_50"].diff(5)
    d["EMA_9"]  = preco.ewm(span=9, adjust=False).mean()

    if "volume" in d.columns:
        d["Vol_Media_20"] = d["volume"].rolling(20).mean()
    else:
        d["Vol_Media_20"] = 0

    delta = preco.diff()
    ganho = delta.clip(lower=0).rolling(14).mean()
    perda = (-delta.clip(upper=0)).rolling(14).mean()
    rs = ganho / perda
    d["RSI"] = 100 - (100 / (1 + rs))

    ema12 = preco.ewm(span=12, adjust=False).mean()
    ema26 = preco.ewm(span=26, adjust=False).mean()
    d["MACD"]      = ema12 - ema26
    d["MACD_sig"]  = d["MACD"].ewm(span=9, adjust=False).mean()
    d["MACD_hist"] = d["MACD"] - d["MACD_sig"]

    d["BB_mid"] = preco.rolling(20).mean()
    desvio = preco.rolling(20).std()
    d["BB_up"]  = d["BB_mid"] + 2 * desvio
    d["BB_low"] = d["BB_mid"] - 2 * desvio

    if all(c in d.columns for c in ["high", "low", "close"]):
        high, low, close = d["high"], d["low"], d["close"]
        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        d["ATR"] = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1).rolling(14).mean()
    else:
        d["ATR"] = preco.rolling(14).std()

    return d


def gerar_sinal(row, coluna_preco="close", macro_score=0, lstm_variacao=None,
                perfil="equilibrado", confluencia=0, confluencia_motivo="",
                tipo="Ação"):
    preco_atual = row[coluna_preco]
    score = 0
    motivos = []

    if lstm_variacao is not None and lstm_variacao < -3.0:
        return "🚫 BLOQUEADO", 0, f"LSTM {lstm_variacao:.1f}% (queda forte)"

    em_alta_forte = (
        pd.notna(row["SMA_50"]) and pd.notna(row["SMA_50_slope"]) and
        preco_atual > row["SMA_50"] and row["SMA_50_slope"] > 0 and
        pd.notna(row["SMA_21"]) and row["SMA_21"] > row["SMA_50"]
    )
    em_baixa_forte = (
        pd.notna(row["SMA_50"]) and pd.notna(row["SMA_50_slope"]) and
        preco_atual < row["SMA_50"] and row["SMA_50_slope"] < 0 and
        pd.notna(row["SMA_21"]) and row["SMA_21"] < row["SMA_50"]
    )

    rsi = row["RSI"]
    if pd.notna(rsi):
        if rsi < 25:   pts_rsi = 3;  txt = f"RSI {rsi:.0f} sobrevendido"
        elif rsi < 35: pts_rsi = 2;  txt = f"RSI {rsi:.0f} sobrevendido"
        elif rsi < 45: pts_rsi = 1;  txt = f"RSI {rsi:.0f} baixo"
        elif rsi < 55: pts_rsi = 0;  txt = f"RSI {rsi:.0f} neutro"
        elif rsi < 65: pts_rsi = -1; txt = f"RSI {rsi:.0f} alto"
        elif rsi < 75: pts_rsi = -2; txt = f"RSI {rsi:.0f} sobrecomprado"
        else:          pts_rsi = -3; txt = f"RSI {rsi:.0f} sobrecomprado"
        if em_alta_forte and pts_rsi < 0:
            pts_rsi = pts_rsi // 2; txt += " (atenuado)"
        if em_baixa_forte and pts_rsi > 0:
            pts_rsi = pts_rsi // 2; txt += " (atenuado)"
        score += pts_rsi
        motivos.append(txt)

    if pd.notna(row["SMA_9"]) and pd.notna(row["SMA_21"]):
        if row["SMA_9"] > row["SMA_21"]:
            score += 1; motivos.append("SMA9>SMA21")
        else:
            score -= 1; motivos.append("SMA9<SMA21")

    if pd.notna(row["SMA_50"]):
        if preco_atual > row["SMA_50"]:
            score += 1; motivos.append("Acima SMA50")
        else:
            score -= 1; motivos.append("Abaixo SMA50")

    if pd.notna(row["MACD"]) and pd.notna(row["MACD_sig"]):
        if row["MACD"] > row["MACD_sig"]:
            score += 1; motivos.append("MACD+")
        else:
            score -= 1; motivos.append("MACD-")

    if pd.notna(row["BB_low"]) and pd.notna(row["BB_up"]):
        if preco_atual <= row["BB_low"]:
            score += 1; motivos.append("Banda inf")
        elif preco_atual >= row["BB_up"]:
            if not em_alta_forte:
                score -= 1; motivos.append("Banda sup")
            else:
                motivos.append("Banda sup (força)")

    if em_alta_forte:
        score += 1; motivos.append("Bônus tendência")
    if em_baixa_forte:
        score -= 1; motivos.append("Penalidade tendência")

    if macro_score != 0:
        score += macro_score
        motivos.append(f"Macro {macro_score:+d}")

    if lstm_variacao is not None:
        if lstm_variacao > 2.0:
            score += 1; motivos.append(f"LSTM +{lstm_variacao:.1f}%")
        elif lstm_variacao < -2.0:
            score -= 1; motivos.append(f"LSTM {lstm_variacao:.1f}%")

    if confluencia != 0:
        score += confluencia
        motivos.append(f"MTF {confluencia_motivo}")

    if score >= 7:    veredito = "🟢🟢 COMPRA FORTE"
    elif score >= 4:  veredito = "🟢 COMPRAR"
    elif score == 3:  veredito = "🟢 COMPRAR"
    elif score == 2 and em_alta_forte: veredito = "🟢 COMPRAR (conf.)"
    elif score <= -7: veredito = "🔴🔴 VENDA FORTE"
    elif score <= -4: veredito = "🔴 VENDER"
    elif score <= -3: veredito = "🔴 VENDER"
    else:             veredito = "🟡 AGUARDAR"

    return veredito, score, " | ".join(motivos)


def calcular_alvo_stop(df, perfil="equilibrado", tipo="Ação"):
    cfg = PERFIS[perfil]
    d = calcular_indicadores(df, coluna_preco="close")
    ultima = d.iloc[-1]
    preco = float(ultima["close"])
    atr = float(ultima["ATR"]) if pd.notna(ultima["ATR"]) else preco * 0.02
    casas = _precisao(preco)

    if tipo == "Cripto":
        # v11: Multiplicadores maiores
        mult_alvo = cfg["mult_alvo"] * 2.0   # 6.0
        mult_stop = cfg["mult_stop"] * 2.33  # 3.5
    else:
        mult_alvo = cfg["mult_alvo"]
        mult_stop = cfg["mult_stop"]

    alvo = round(preco + mult_alvo * atr, casas)
    stop = round(preco - mult_stop * atr, casas)
    return preco, alvo, stop, atr


# ==========================================
# LSTM
# ==========================================
import numpy as np

try:
    import tensorflow as tf
    from tensorflow.keras.models import Sequential, load_model
    from tensorflow.keras.layers import LSTM, Dense, Dropout, Input
    from tensorflow.keras.callbacks import EarlyStopping
    from sklearn.preprocessing import MinMaxScaler
    import joblib
    _lstm_disponivel = True
except Exception as e:
    print(f"⚠️ LSTM indisponível: {e}")
    _lstm_disponivel = False


if _lstm_disponivel:
    np.random.seed(42)
    tf.random.set_seed(42)


def _preparar_dados_lstm(df, janela=JANELA):
    serie = df["close"].values.reshape(-1, 1)
    scaler = MinMaxScaler(feature_range=(0, 1))
    # Ajuste do scaler SOMENTE nos dados de treinamento.
    corte_serie = max(janela + 1, int(len(serie) * PROPORCAO_TREINO))
    scaler.fit(serie[:corte_serie])
    serie_norm = scaler.transform(serie)

    X, y = [], []
    for i in range(janela, len(serie_norm)):
        X.append(serie_norm[i-janela:i, 0])
        y.append(serie_norm[i, 0])

    X = np.array(X).reshape(-1, janela, 1)
    y = np.array(y)
    return X, y, scaler


def _construir_modelo(janela=JANELA):
    modelo = Sequential([
        Input(shape=(janela, 1)),
        LSTM(50, return_sequences=True),
        Dropout(0.2),
        LSTM(50),
        Dropout(0.2),
        Dense(25, activation="relu"),
        Dense(1),
    ])
    modelo.compile(optimizer="adam", loss="mse")
    return modelo


def treinar_lstm(ativo, df, forcar_retreino=False):
    if not _lstm_disponivel:
        return None, None

    caminho_modelo = f"{PASTA_MODELOS}/{ativo}_lstm.keras"
    caminho_scaler = f"{PASTA_MODELOS}/{ativo}_scaler.pkl"

    if not forcar_retreino and os.path.exists(caminho_modelo):
        try:
            return load_model(caminho_modelo), joblib.load(caminho_scaler)
        except Exception as e:
            print(f"   ⚠️ Erro carregando modelo de {ativo}: {e}")

    if not forcar_retreino:
        return None, None

    print(f"   🧠 Treinando LSTM para {ativo}...")
    X, y, scaler = _preparar_dados_lstm(df)

    if len(X) < 100:
        print(f"   ⚠️ Dados insuficientes para {ativo}")
        return None, None

    corte = int(len(X) * PROPORCAO_TREINO)
    modelo = _construir_modelo()
    early = EarlyStopping(monitor="val_loss", patience=5, restore_best_weights=True)

    hist = modelo.fit(
        X[:corte], y[:corte],
        validation_data=(X[corte:], y[corte:]),
        epochs=EPOCAS, batch_size=BATCH,
        callbacks=[early], verbose=0,
    )
    print(f"   ✅ {ativo} treinado — val_loss: {hist.history['val_loss'][-1]:.6f}")

    modelo.save(caminho_modelo)
    joblib.dump(scaler, caminho_scaler)
    return modelo, scaler


def prever_proximo_preco(ativo, df, modelo=None, scaler=None):
    if not _lstm_disponivel:
        return None
    if modelo is None or scaler is None:
        return None

    # Para prever a próxima vela, usar as últimas JANELA velas.
    # Nunca ajustar outro scaler durante a inferência.
    if len(df) < JANELA:
        return None
    ultimos = df["close"].to_numpy(dtype=float)[-JANELA:].reshape(-1, 1)
    entrada = scaler.transform(ultimos).reshape(1, JANELA, 1)
    prev_norm = modelo.predict(entrada, verbose=0)[0][0]
    previsao = scaler.inverse_transform([[prev_norm]])[0][0]

    preco_atual = float(df["close"].iloc[-1])
    variacao_pct = (previsao / preco_atual - 1) * 100

    # A amplitude prevista NÃO é uma medida estatística de confiança.
    confianca = "Não calibrada"

    return {
        "preco_atual":  preco_atual,
        "previsao":     float(previsao),
        "variacao_pct": variacao_pct,
        "tendencia":    "📈 ALTA" if variacao_pct > 0 else "📉 QUEDA",
        "confianca":    confianca,
    }


# ==========================================
# ANÁLISE EM LOTE
# ==========================================
def analisar_ativo(nome, df, macro_score=0, lstm_variacao=None,
                   perfil="equilibrado", confluencia=0, confluencia_motivo=""):
    if df is None or df.empty or len(df) < 30:
        return {"Ativo": nome, "Preço": None, "RSI": None,
                "Score": None, "Veredito": "⚠️ Sem dados", "Motivos": "—",
                "Macro_Score": macro_score,
                "LSTM_variacao": lstm_variacao,
                "LSTM_tendencia": None, "LSTM_confianca": None,
                "MTF": 0, "MTF_Motivo": ""}

    d = calcular_indicadores(df, coluna_preco="close")
    ultima = d.iloc[-1]

    tipo = "Cripto" if _e_cripto(nome) else "Ação"
    if tipo == "Cripto":
        macro_ponderado = int(round(macro_score * 0.6))
    else:
        macro_ponderado = int(round(macro_score * 1.0))

    v, s, m = gerar_sinal(ultima, coluna_preco="close",
                          macro_score=macro_ponderado,
                          lstm_variacao=lstm_variacao,
                          perfil=perfil,
                          confluencia=confluencia,
                          confluencia_motivo=confluencia_motivo,
                          tipo=tipo)

    return {
        "Ativo":          nome,
        "Preço":          round(float(ultima["close"]), _precisao(float(ultima["close"]))),
        "RSI":            round(float(ultima["RSI"]), 1) if pd.notna(ultima["RSI"]) else None,
        "Score":          s,
        "Veredito":       v,
        "Macro_Score":    macro_ponderado,
        "LSTM_variacao":  lstm_variacao,
        "LSTM_tendencia": None,
        "LSTM_confianca": None,
        "MTF":            confluencia,
        "MTF_Motivo":     confluencia_motivo,
        "Motivos":        m,
    }


def _analisar_com_lstm(nome, df, macro_score=0, perfil="equilibrado",
                       confluencia=0, confluencia_motivo=""):
    lstm_variacao = None
    lstm_resultado = None

    if df is not None and not df.empty and len(df) >= 160 and _lstm_disponivel:
        try:
            modelo, scaler = treinar_lstm(nome, df, forcar_retreino=TREINAR_LSTM)
            if modelo is not None:
                prev = prever_proximo_preco(nome, df, modelo, scaler)
                if prev:
                    lstm_variacao = round(prev["variacao_pct"], 2)
                    lstm_resultado = prev
        except Exception as e:
            print(f"   ⚠️ LSTM falhou para {nome}: {e}")

    resultado = analisar_ativo(nome, df, macro_score=macro_score,
                                lstm_variacao=lstm_variacao, perfil=perfil,
                                confluencia=confluencia,
                                confluencia_motivo=confluencia_motivo)

    if lstm_resultado:
        resultado["LSTM_tendencia"] = lstm_resultado["tendencia"]
        resultado["LSTM_confianca"] = lstm_resultado["confianca"]
        resultado["LSTM_previsao"]  = round(lstm_resultado["previsao"], 2)

    return resultado


def rodar_watchlist_completa(perfil=None):
    if perfil is None:
        perfil = PERFIL_ATIVO

    dentro_horario = _dentro_horario_mercado()
    if dentro_horario:
        print(f"   ⏰ Dentro do horário de mercado (BRT {_agora_brt().strftime('%H:%M')}) — ações + cripto")
    else:
        print(f"   🌙 Fora do horário de mercado (BRT {_agora_brt().strftime('%H:%M')}) — cripto + diagnóstico B3 sem negociação")

    print("   🌍 Coletando contexto macro...")
    macro_dfs = buscar_macro()
    contexto_macro = calcular_contexto_macro(macro_dfs)
    macro_score = contexto_macro["score"]
    resumo_macro = " | ".join(contexto_macro["resumo"]) if contexto_macro["resumo"] else "neutro"
    print(f"   🌍 Macro score: {macro_score:+d} | {resumo_macro}")

    resultados = []
    dfs = {}

    print("   🔬 Coletando multi-timeframe...")

    # --- Cripto (sempre, 24/7) ---
    for nome in CRIPTO_WATCHLIST:
        print(f"   🔎 {nome}")
        df = buscar_cripto(nome, periodo="2mo", intervalo="4h")
        dfs[nome] = df
        try:
            dfs_mtf = buscar_mtf(nome, tipo="Cripto")
            confluencia, confluencia_motivo = calcular_confluencia(dfs_mtf)
        except Exception as e:
            print(f"      ⚠️ MTF falhou {nome}: {e}")
            confluencia, confluencia_motivo = 0, ""
        resultados.append(_analisar_com_lstm(nome, df,
                                              macro_score=macro_score,
                                              perfil=perfil,
                                              confluencia=confluencia,
                                              confluencia_motivo=confluencia_motivo))
        time.sleep(0.3)

    # --- Ações: só quando o mercado está aberto (dias úteis, 09:30-18:00 BRT) ---
    if True:  # coleta B3 também fora do pregão, apenas diagnóstico
        for nome, ticker in ACOES_WATCHLIST.items():
            print(f"   🔎 {nome}")
            df = buscar_acao(ticker, periodo="2y", intervalo="1d")
            dfs[nome] = df
            try:
                dfs_mtf = buscar_mtf(nome, tipo="Ação")
                confluencia, confluencia_motivo = calcular_confluencia(dfs_mtf)
            except Exception as e:
                print(f"      ⚠️ MTF falhou {nome}: {e}")
                confluencia, confluencia_motivo = 0, ""
            resultados.append(_analisar_com_lstm(nome, df,
                                                  macro_score=macro_score,
                                                  perfil=perfil,
                                                  confluencia=confluencia,
                                                  confluencia_motivo=confluencia_motivo))
            time.sleep(0.3)
    else:
        print("   ⏭️ Pulando análise de ações (fora do horário)")

    return pd.DataFrame(resultados), dfs
    
# ==========================================
# TELEGRAM
# ==========================================
def enviar_telegram(mensagem, tentativas=3):
    if not _tg_ok:
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": mensagem,
        "parse_mode": "Markdown",
    }
    for t in range(tentativas):
        try:
            r = requests.post(url, data=payload, timeout=10)
            if r.status_code == 200:
                return True
            elif r.status_code == 429:
                time.sleep(5 * (t + 1))
                continue
        except Exception as e:
            if t < tentativas - 1:
                time.sleep(2)
                continue
            print(f"⚠️ Erro Telegram após {tentativas} tentativas: {e}")
    return False


def enviar_telegram_texto(mensagem):
    """Telegram sem parse_mode: títulos de notícias podem conter Markdown."""
    if not _tg_ok:
        return False
    try:
        resposta = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            data={"chat_id": TELEGRAM_CHAT_ID, "text": mensagem}, timeout=10)
        if resposta.status_code != 200:
            print(f"📰 Telegram HTTP {resposta.status_code}")
        return resposta.status_code == 200
    except requests.RequestException as exc:
        print(f"📰 Telegram indisponível: {type(exc).__name__}")
        return False



# ==========================================
# V14 — RESUMO DE MERCADO NO TELEGRAM
# Apenas observação: não abre ordens e não altera a estratégia.
# Estado salvo no telegram_state_v12.json (já persistido no workflow).
# ==========================================
def enviar_resumo_mercado_v14(tabela, novas=None, fechamentos=None):
    if tabela is None or tabela.empty:
        print("📨 Resumo v14: sem ativos válidos")
        return False
    if not _tg_ok:
        print("📨 Resumo v14: Telegram não configurado")
        return False
    if _tg_pausado():
        print("📨 Resumo v14: notificações pausadas pelo usuário")
        return False

    agora = datetime.now(timezone.utc)
    # Uma mensagem por janela de quatro horas, inclusive em execução manual.
    janela = f"{agora:%Y-%m-%d}-{agora.hour // 4}"
    estado = _carregar_tg_state()
    if estado.get("ultimo_resumo_v14") == janela:
        print("📨 Resumo v14: já enviado nesta janela de 4 horas")
        return False

    linhas = [
        "📊 ROBÔ TRADER V14 — RESUMO DE MERCADO",
        "🧪 SIMULAÇÃO / OBSERVAÇÃO — não é ordem de negociação",
        f"🕒 {(_agora_brt()).strftime('%d/%m/%Y %H:%M')} BRT",
        "",
    ]
    for _, item in tabela.iterrows():
        ativo = str(item.get("Ativo", "?"))
        preco = pd.to_numeric(item.get("Preço"), errors="coerce")
        score = pd.to_numeric(item.get("Score"), errors="coerce")
        if pd.isna(preco) or pd.isna(score):
            linhas.append(f"• {ativo}: dados insuficientes — sem decisão")
            continue
        veredito = str(item.get("Veredito", "AGUARDAR"))
        lstm = pd.to_numeric(item.get("LSTM_variacao"), errors="coerce")
        lstm_txt = f"{lstm:+.1f}%" if pd.notna(lstm) else "indisponível"
        minimo = SCORE_MIN_CRIPTO if _e_cripto(ativo) else SCORE_MIN_ACAO
        linhas.append(f"• {ativo}: R$ {float(preco):,.2f} | score {int(score):+d} | {veredito}")
        linhas.append(f"  LSTM: {lstm_txt} | mínimo para entrada: {minimo}")
        if pd.notna(lstm) and ((lstm > 2 and score < 0) or (lstm < -2 and score > 0)):
            linhas.append("  ⚠️ Divergência entre LSTM e indicadores")
        if "VENDER" in veredito.upper() or "VENDA FORTE" in veredito.upper():
            linhas.append("  ℹ️ Veredito de análise; não implica venda sem posição")
        elif int(score) < minimo:
            linhas.append("  ⏳ Score abaixo do mínimo; sem entrada por esse critério")

    linhas.extend([
        "",
        f"🟢 Entradas simuladas neste ciclo: {', '.join(novas) if novas else 'nenhuma'}",
        f"🔴 Saídas simuladas neste ciclo: {', '.join(fechamentos) if fechamentos else 'nenhuma'}",
        "📌 Veredito técnico não equivale a operação executada.",
    ])
    mensagem = "\n".join(linhas)
    # Telegram aceita até 4096 caracteres por mensagem; manter margem.
    if len(mensagem) > 3800:
        mensagem = mensagem[:3750] + "\n… (resumo abreviado)"
    enviado = enviar_telegram_texto(mensagem)
    if enviado:
        estado["ultimo_resumo_v14"] = janela
        _salvar_tg_state(estado)
        print("📨 Resumo v14: enviado ao Telegram")
    else:
        print("⚠️ Resumo v14: falha no envio; tentará na próxima execução")
    return enviado


def alerta_compra(ativo, preco, alvo, stop, veredito, lstm_pct, lstm_tend, perfil, estado_cb="normal", valor_trade=None):
    lstm_str = f"{lstm_pct:+.2f}% {lstm_tend}" if lstm_pct is not None else "n/a"
    casas = _precisao(preco)
    cb_emoji = {"normal": "🟢", "cauteloso": "🟡", "defensivo": "🔴"}.get(estado_cb, "⚪")
    valor_str = f"💡 Sugestão Kelly: R$ {valor_trade:,.2f}\n" if valor_trade else ""
    msg = (
        f"🟢 *SINAL DE COMPRA* 🟢\n\n"
        f"📌 Ativo: `{ativo}`\n"
        f"💰 Preço: {preco:,.{casas}f}\n"
        f"🎯 Alvo: {alvo:,.{casas}f}\n"
        f"🛑 Stop inicial: {stop:,.{casas}f}\n"
        f"{valor_str}"
        f"📊 Veredito: {veredito}\n"
        f"🧠 LSTM: {lstm_str}\n"
        f"⚙️ Perfil: {perfil} | {cb_emoji} CB: {estado_cb}\n\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )
    enviar_telegram(msg)


def alerta_venda(ativo, preco_compra, preco_venda, lucro_rs, lucro_pct, motivo, parcial=False):
    emoji = "✅" if lucro_rs > 0 else "❌"
    tipo  = "PARCIAL" if parcial else "TOTAL"
    casas = _precisao(preco_venda)
    msg = (
        f"{emoji} *VENDA {tipo}* {emoji}\n\n"
        f"📌 Ativo: `{ativo}`\n"
        f"💵 Entrada: {preco_compra:,.{casas}f}\n"
        f"💵 Saída: {preco_venda:,.{casas}f}\n"
        f"💸 Lucro: R$ {lucro_rs:,.2f} ({lucro_pct:+.2f}%)\n"
        f"📋 Motivo: {motivo}\n\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )
    enviar_telegram(msg)


def alerta_trailing(ativo, stop_antigo, stop_novo, preco_atual, dist_atr=None, atr=None):
    casas = _precisao(preco_atual)
    extra = ""
    if dist_atr is not None and atr is not None and atr > 0:
        extra = f"📐 Distância: {dist_atr:.2f}× ATR ({atr:.{casas}f})\n"
    msg = (
        f"📈 *TRAILING STOP ATUALIZADO*\n\n"
        f"📌 Ativo: `{ativo}`\n"
        f"💰 Preço atual: {preco_atual:,.{casas}f}\n"
        f"🛑 Stop: {stop_antigo:,.{casas}f} → *{stop_novo:,.{casas}f}*\n"
        f"{extra}\n"
        f"🔒 Lucro protegido\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )
    enviar_telegram(msg)


def alerta_let_winner(ativo, alvo, lstm_pct):
    casas = _precisao(alvo)
    msg = (
        f"🎯 *ALVO ATINGIDO — POSIÇÃO MANTIDA*\n\n"
        f"📌 Ativo: `{ativo}`\n"
        f"🎯 Alvo batido: {alvo:,.{casas}f}\n"
        f"🛑 Stop movido para o alvo (lucro garantido)\n"
        f"🧠 LSTM prevê: +{lstm_pct:.2f}% 📈\n"
        f"📊 SMA9 > SMA21 (tendência de alta)\n\n"
        f"📈 Trailing continua ativo. Posição segue aberta.\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )
    enviar_telegram(msg)


def alerta_reversao_pendente(ativo, preco_atual):
    casas = _precisao(preco_atual)
    msg = (
        f"⚠️ *REVERSÃO PENDENTE*\n\n"
        f"📌 Ativo: `{ativo}`\n"
        f"💰 Preço atual: {preco_atual:,.{casas}f}\n\n"
        f"🔴 Sinal de venda detectado (1ª confirmação)\n"
        f"⏳ Aguardando 2ª confirmação no próximo ciclo\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )
    enviar_telegram(msg)


# ==========================================
# TELEGRAM — COMANDOS
# ==========================================
def _carregar_tg_state():
    if os.path.exists(ARQUIVO_TG_STATE):
        try:
            with open(ARQUIVO_TG_STATE, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"offset": 0, "pausado": False, "ultimo_ciclo": None}


def _salvar_tg_state(state):
    with open(ARQUIVO_TG_STATE, "w") as f:
        json.dump(state, f, indent=2)


def _tg_pausado():
    return _carregar_tg_state().get("pausado", False)


def _cmd_help():
    return (
        "🤖 *COMANDOS DISPONÍVEIS*\n\n"
        "*/ping* — Robô está ativo?\n"
        "*/status* — Status completo\n"
        "*/portfolio* — Posições abertas\n"
        "*/sinais* — Últimos sinais\n"
        "*/bloqueados* — Ativos em bloqueio\n"
        "*/pausar* — Pausa novas entradas\n"
        "*/retomar* — Retoma operação\n"
        "*/help* — Esta lista"
    )


def _cmd_ping():
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    s = _carregar_tg_state()
    ultimo = s.get("ultimo_ciclo") or "primeira execução"
    cb = _carregar_circuit_breaker()
    pausado = "⏸️ SIM" if s.get("pausado") else "▶️ NÃO"
    return (
        f"🏓 *PONG!*\n\n"
        f"✅ Robô *ATIVO*\n"
        f"📅 Agora: {agora}\n"
        f"⏱️ Último ciclo: {ultimo}\n"
        f"🔌 CB: {cb['estado'].upper()}\n"
        f"⏸️ Pausado: {pausado}"
    )


def _cmd_status():
    cb = _carregar_circuit_breaker()
    portfolio = carregar_portfolio()
    abertas = len(portfolio[portfolio["Status"] == "ABERTO"])
    fechadas = len(portfolio[portfolio["Status"] == "FECHADO"])
    s = _carregar_tg_state()
    pausado = "⏸️ SIM" if s.get("pausado") else "▶️ NÃO"
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    return (
        f"📊 *STATUS DO ROBÔ*\n\n"
        f"📅 {agora}\n"
        f"🔌 Circuit Breaker: *{cb['estado'].upper()}*\n"
        f"⏸️ Pausado manualmente: {pausado}\n"
        f"💼 Posições abertas: {abertas}\n"
        f"📁 Fechadas: {fechadas}\n"
        f"🔒 Bloqueados: {', '.join(ATIVOS_BLOQUEADOS) if ATIVOS_BLOQUEADOS else 'Nenhum'}"
    )


def _cmd_portfolio():
    df = carregar_portfolio()
    abertas = df[df["Status"] == "ABERTO"]
    if abertas.empty:
        return "💼 *PORTFÓLIO VAZIO*\n\nNenhuma posição aberta."
    linhas = ["💼 *POSIÇÕES ABERTAS*\n"]
    for _, p in abertas.iterrows():
        linhas.append(
            f"📌 `{p['Ativo']}` | Entrada: {p['Preco_Compra']:.2f} | "
            f"Alvo: {p['Alvo']:.2f} | Stop: {p['Stop_Atual']:.2f}"
        )
    return "\n".join(linhas)


def _cmd_sinais():
    if not os.path.exists(ARQUIVO_LOG):
        return "📭 Sem histórico de sinais."
    try:
        df = pd.read_csv(ARQUIVO_LOG)
        ultimo = df["DataHora"].max()
        df_ult = df[df["DataHora"] == ultimo]
        linhas = [f"📊 *SINAIS — {ultimo}*\n"]
        for _, r in df_ult.iterrows():
            linhas.append(f"`{r['Ativo']:<6}` Score {r['Score']:>3} | {r['Veredito']}")
        return "\n".join(linhas)
    except Exception:
        return "📭 Sem sinais disponíveis."


def _cmd_bloqueados():
    if not ATIVOS_BLOQUEADOS:
        return "✅ Nenhum ativo bloqueado."
    return (
        f"🔒 *ATIVOS BLOQUEADOS*\n\n"
        + "\n".join(f"• {a}" for a in ATIVOS_BLOQUEADOS)
        + "\n\n_Só liberam com sinal excepcional_"
    )


def processar_comando(msg):
    cmd = msg.split()[0].lower()
    if cmd in ["/help", "/start"]:
        return _cmd_help()
    elif cmd == "/ping":
        return _cmd_ping()
    elif cmd == "/status":
        return _cmd_status()
    elif cmd == "/portfolio":
        return _cmd_portfolio()
    elif cmd == "/sinais":
        return _cmd_sinais()
    elif cmd == "/bloqueados":
        return _cmd_bloqueados()
    elif cmd == "/pausar":
        s = _carregar_tg_state()
        s["pausado"] = True
        _salvar_tg_state(s)
        return "⏸️ *ROBÔ PAUSADO*\n\nNovas entradas bloqueadas.\nPosições abertas continuam sendo gerenciadas."
    elif cmd == "/retomar":
        s = _carregar_tg_state()
        s["pausado"] = False
        _salvar_tg_state(s)
        return "▶️ *ROBÔ RETOMADO*\n\nNovas entradas liberadas."
    else:
        return None


def processar_comandos_telegram():
    """Chamado no início de cada ciclo. Lê comandos novos e responde."""
    if not _tg_ok:
        return
    state = _carregar_tg_state()
    offset = state.get("offset", 0)
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    try:
        r = requests.get(url, params={"offset": offset, "timeout": 0}, timeout=10)
        if r.status_code != 200:
            return
        data = r.json()
        updates = data.get("result", [])
        for u in updates:
            uid = u.get("update_id", 0)
            msg_obj = u.get("message", {})
            chat_id = str(msg_obj.get("chat", {}).get("id", ""))
            if chat_id != str(TELEGRAM_CHAT_ID):
                offset = uid + 1
                continue
            msg = msg_obj.get("text", "")
            if msg.startswith("/"):
                resposta = processar_comando(msg)
                if resposta:
                    enviar_telegram(resposta)
            offset = uid + 1
        state["offset"] = offset
        state["ultimo_ciclo"] = datetime.now().strftime("%d/%m/%Y %H:%M")
        _salvar_tg_state(state)
    except Exception as e:
        print(f"⚠️ Erro comandos Telegram: {e}")


# ==========================================
# AUTO-TRADING
# ==========================================
def verificar_posicoes_abertas(tabela, dfs, perfil=None):
    if perfil is None:
        perfil = PERFIL_ATIVO
    cfg = PERFIS[perfil]

    portfolio = carregar_portfolio()
    abertas = portfolio[portfolio["Status"] == "ABERTO"]
    fechamentos = []

    for _, pos in abertas.iterrows():
        ativo = pos["Ativo"]
        if not _e_cripto(ativo) and not _dentro_horario_mercado():
            continue
        df = dfs.get(ativo)
        if df is None or df.empty:
            continue

        tipo = "Cripto" if _e_cripto(ativo) else "Ação"
        preco_atual = float(df["close"].iloc[-1])
        preco_compra = float(pos["Preco_Compra"])
        alvo = float(pos["Alvo"])
        casas = _precisao(preco_atual)

        stop_atual_raw = pos.get("Stop_Atual")
        if pd.isna(stop_atual_raw):
            stop_atual_raw = pos.get("Stop_Inicial")
        if pd.isna(stop_atual_raw):
            stop_atual_raw = pos.get("Stop")
        stop_atual = float(stop_atual_raw) if pd.notna(stop_atual_raw) else preco_compra * 0.98

        qtd_restante_raw = pos.get("Qtd_Restante")
        if pd.isna(qtd_restante_raw):
            qtd_restante_raw = pos.get("Qtd")
        qtd_restante = float(qtd_restante_raw) if pd.notna(qtd_restante_raw) else 0

        # --- Trailing por ATR ---
        lucro_pct = (preco_atual / preco_compra - 1) * 100
        if lucro_pct >= cfg["trailing_ativa_em"]:
            d_pos = calcular_indicadores(df, coluna_preco="close")
            atr_atual = float(d_pos["ATR"].iloc[-1]) if pd.notna(d_pos["ATR"].iloc[-1]) else preco_atual * 0.02
            dist_pct = calcular_trailing_por_atr(preco_atual, atr_atual, tipo, perfil)
            novo_stop = preco_atual * (1 - dist_pct)

            novo_stop_arred = round(novo_stop, casas)
            stop_atual_arred = round(stop_atual, casas)
            if novo_stop_arred > stop_atual_arred:
                atualizar_trailing(ativo, preco_atual, dist_pct * 100)
                dist_em_atr = (preco_atual - novo_stop_arred) / atr_atual if atr_atual > 0 else 0
                alerta_trailing(ativo, stop_atual_arred, novo_stop_arred, preco_atual,
                                dist_atr=dist_em_atr, atr=atr_atual)
                stop_atual = novo_stop_arred

        # --- Alvo atingido (let winners run) ---
        if preco_atual >= alvo:
            linha = tabela[tabela["Ativo"] == ativo]
            lstm_pct = None
            sma_alta = False
            if not linha.empty:
                lstm_pct = linha.iloc[0].get("LSTM_variacao")
                d = calcular_indicadores(df, coluna_preco="close")
                ultima = d.iloc[-1]
                if pd.notna(ultima["SMA_9"]) and pd.notna(ultima["SMA_21"]):
                    sma_alta = ultima["SMA_9"] > ultima["SMA_21"]

            lstm_positivo = (lstm_pct is not None and lstm_pct > 0)

            if lstm_positivo and sma_alta and qtd_restante > 0:
                df_port = carregar_portfolio()
                mask = (df_port["Ativo"] == ativo) & (df_port["Status"] == "ABERTO")
                if not df_port[mask].empty:
                    idx2 = df_port[mask].index[0]
                    df_port.at[idx2, "Stop_Atual"] = round(alvo, casas)
                    salvar_portfolio(df_port)
                alerta_let_winner(ativo, alvo, lstm_pct)
                stop_atual = round(alvo, casas)
            else:
                res = registrar_venda(ativo, preco_atual, motivo="🎯 Alvo")
                if res:
                    alerta_venda(res["ativo"], res["preco_compra"], res["preco_venda"],
                                 res["lucro_rs"], res["lucro_pct"], "🎯 Alvo")
                    resetar_stops_consecutivos()
                    registrar_cooldown(ativo, motivo="Alvo")
                remover_reversao_pendente(ativo)
                fechamentos.append(ativo)
                continue

        # --- Stop com confirmação de 1 ciclo ---
        if preco_atual <= stop_atual:
            if True:  # V17: saída simulada no primeiro preço observado abaixo do stop
                motivo = "🛑 Stop" if stop_atual == float(pos["Stop_Inicial"] or 0) else "📉 Trailing Stop"
                res = registrar_venda(ativo, preco_atual, motivo=motivo)
                if res:
                    alerta_venda(res["ativo"], res["preco_compra"], res["preco_venda"],
                                 res["lucro_rs"], res["lucro_pct"], motivo)
                    registrar_cooldown(ativo, motivo="Stop")
                    registrar_stop_no_circuit()
                remover_stop_pendente(ativo)
                remover_reversao_pendente(ativo)
                fechamentos.append(ativo)
                continue
            else:
                registrar_stop_pendente(ativo, preco_atual)
                print(f"   ⏳ {ativo} stop acionado — aguardando confirmação no próximo ciclo")
                continue
        else:
            if stop_esta_pendente(ativo):
                remover_stop_pendente(ativo)
                print(f"   ✅ {ativo} recuperou — stop pendente cancelado")

        # --- Reversão técnica ---
        linha = tabela[tabela["Ativo"] == ativo]
        if not linha.empty and "VENDER" in str(linha.iloc[0]["Veredito"]):
            if tipo == "Cripto":
                try:
                    data_compra = datetime.strptime(pos["Data_Compra"], "%Y-%m-%d %H:%M")
                    idade_h = (datetime.now() - data_compra).total_seconds() / 3600
                except Exception:
                    idade_h = 999

                if idade_h < CRIPTO_TEMPO_MIN_REVERSAO_H:
                    print(f"   ⏳ {ativo} reversão ignorada (idade {idade_h:.1f}h < "
                          f"{CRIPTO_TEMPO_MIN_REVERSAO_H}h)")
                    continue

                if reversao_esta_pendente(ativo):
                    res = registrar_venda(ativo, preco_atual, motivo="🔴 Reversão técnica")
                    if res:
                        alerta_venda(res["ativo"], res["preco_compra"], res["preco_venda"],
                                     res["lucro_rs"], res["lucro_pct"], "🔴 Reversão")
                        registrar_cooldown(ativo, motivo="Reversão")
                        registrar_stop_no_circuit()
                    remover_reversao_pendente(ativo)
                    fechamentos.append(ativo)
                else:
                    registrar_reversao_pendente(ativo)
                    alerta_reversao_pendente(ativo, preco_atual)
                    print(f"   ⏳ {ativo} reversão pendente (1ª confirmação)")
            else:
                res = registrar_venda(ativo, preco_atual, motivo="🔴 Reversão técnica")
                if res:
                    alerta_venda(res["ativo"], res["preco_compra"], res["preco_venda"],
                                 res["lucro_rs"], res["lucro_pct"], "🔴 Reversão")
                    registrar_cooldown(ativo, motivo="Reversão")
                    registrar_stop_no_circuit()
                fechamentos.append(ativo)
        else:
            if reversao_esta_pendente(ativo):
                remover_reversao_pendente(ativo)
                print(f"   ✅ {ativo} reversão cancelada (veredito mudou)")

    return fechamentos


def calcular_correlacao(df1, df2, janela=None):
    janela = janela or CORR_JANELA_DIAS
    if df1 is None or df2 is None:
        return 0.0
    if len(df1) < 10 or len(df2) < 10:
        return 0.0
    try:
        r1 = df1["close"].pct_change().dropna().tail(janela)
        r2 = df2["close"].pct_change().dropna().tail(janela)
        n = min(len(r1), len(r2))
        if n < 10:
            return 0.0
        r1 = r1.tail(n).reset_index(drop=True)
        r2 = r2.tail(n).reset_index(drop=True)
        corr = r1.corr(r2)
        if pd.isna(corr):
            return 0.0
        return float(corr)
    except Exception:
        return 0.0


def ativo_muito_correlacionado(ativo_novo, df_novo, portfolio_aberto, dfs):
    for _, pos in portfolio_aberto.iterrows():
        ativo_aberto = pos["Ativo"]
        if ativo_aberto == ativo_novo:
            continue
        df_aberto = dfs.get(ativo_aberto)
        corr = calcular_correlacao(df_novo, df_aberto)
        if abs(corr) >= CORR_LIMITE:
            return True, f"correlação {corr:+.2f} com {ativo_aberto}", ativo_aberto, corr
    return False, "", "", 0.0


def calcular_var_posicao(df, valor_posicao, confianca=None, janela=None):
    confianca = confianca or VAR_CONFIANCA
    janela = janela or VAR_JANELA_DIAS

    if df is None or len(df) < janela:
        return valor_posicao * 0.05

    retornos = df["close"].pct_change().dropna().tail(janela)
    if len(retornos) < 10:
        return valor_posicao * 0.05

    var_pct = abs(np.percentile(retornos, (1 - confianca) * 100))
    var_rs = var_pct * valor_posicao
    return var_rs


def calcular_var_portfolio(posicoes, dfs):
    var_total = 0.0
    for _, pos in posicoes.iterrows():
        ativo = pos["Ativo"]
        qtd = float(pos.get("Qtd_Restante") or pos.get("Qtd") or 0)
        preco = float(pos.get("Preco_Compra") or 0)
        valor_pos = qtd * preco
        if valor_pos <= 0:
            continue
        df = dfs.get(ativo)
        var_pos = calcular_var_posicao(df, valor_pos)
        var_total += var_pos
    return var_total


def var_permite_abrir(novo_var, dfs):
    portfolio = carregar_portfolio()
    abertas = portfolio[portfolio["Status"] == "ABERTO"]

    var_atual = calcular_var_portfolio(abertas, dfs)
    var_limite = KELLY_CAPITAL * VAR_LIMITE_PCT

    if var_atual + novo_var > var_limite:
        return False, var_atual, var_limite
    return True, var_atual, var_limite


def calcular_kelly(score, preco_entrada, alvo, stop):
    """Teto de alocação conservador; não aplica Kelly sem probabilidades calibradas."""
    if preco_entrada <= 0 or stop <= 0 or stop >= preco_entrada:
        return 0.0
    risco_pct = (preco_entrada - stop) / preco_entrada
    if risco_pct <= 0:
        return 0.0
    teto_risco = CAPITAL_INICIAL * RISCO_MAXIMO_POR_OPERACAO_PCT / risco_pct
    return round(max(0.0, min(VALOR_POR_TRADE, teto_risco, KELLY_MAX_VALOR)), 2)


def abrir_novas_posicoes(tabela, dfs, perfil=None):
    if perfil is None:
        perfil = PERFIL_ATIVO

    estado_cb, score_extra, tamanho_pct, pausado = verificar_circuit_breaker()
    print(f"   🔌 Circuit breaker: {estado_cb.upper()} | score_extra=+{score_extra} | tamanho={int(tamanho_pct*100)}%")

    if pausado:
        print(f"   ⏸️ PAUSADO (circuit breaker defensivo). Sem novas entradas.")
        return []

    if _tg_pausado():
        print(f"   ⏸️ PAUSADO manualmente via Telegram. Sem novas entradas.")
        return []

    portfolio = carregar_portfolio()
    if len(portfolio[portfolio["Status"] == "ABERTO"]) >= MAX_POSICOES:
        print(f"   ⛔ Limite de {MAX_POSICOES} posições atingido. Pulando novas aberturas.")
        return []

    novas = []
    for _, row in tabela.iterrows():
        ativo = row["Ativo"]
        veredito = str(row["Veredito"])
        if "COMPRA" not in veredito:
            continue

        tipo = "Cripto" if _e_cripto(ativo) else "Ação"

        # Bloqueia abertura de AÇÃO fora do horário de mercado
        if tipo == "Ação" and not _dentro_horario_mercado():
            continue

        # ==========================================
        # BLOQUEIO INTELIGENTE
        # ==========================================
        if _ativo_bloqueado(ativo):
            score_atual = row.get("Score") or 0
            lstm_atual = row.get("LSTM_variacao")
            mtf_atual = row.get("MTF")
            rsi_atual = row.get("RSI")

            if (score_atual >= BLOQUEIO_OVERRIDE_SCORE_MIN and
                lstm_atual is not None and lstm_atual >= BLOQUEIO_OVERRIDE_LSTM_MIN and
                mtf_atual == BLOQUEIO_OVERRIDE_MTF and
                rsi_atual is not None and
                BLOQUEIO_OVERRIDE_RSI_MIN <= rsi_atual <= BLOQUEIO_OVERRIDE_RSI_MAX):
                print(f"   🚀 {ativo} LIBERADO por sinal excepcional")
            else:
                print(f"   🔒 {ativo} bloqueado (histórico ruim)")
                continue

        # ==========================================
        # SCORE MÍNIMO ADAPTATIVO
        # ==========================================
        if tipo == "Cripto":
            score_minimo = SCORE_MIN_CRIPTO + score_extra
        else:
            score_minimo = SCORE_MIN_ACAO + score_extra

        score_ativo = row.get("Score")
        if pd.isna(score_ativo) or score_ativo < score_minimo:
            print(f"   ⚠️ {ativo} score {score_ativo} < mínimo {score_minimo}")
            continue

        # ==========================================
        # LSTM OBRIGATÓRIO PARA CRIPTO
        # ==========================================
        if tipo == "Cripto":
            lstm_val = row.get("LSTM_variacao")
            if pd.isna(lstm_val) or lstm_val <= LSTM_MIN_CRIPTO:
                print(f"   🧠 {ativo} bloqueado: LSTM {lstm_val} (precisa > {LSTM_MIN_CRIPTO})")
                continue

        if em_cooldown(ativo):
            print(f"   ⏸️ {ativo} em cooldown, pulando.")
            continue

        portfolio = carregar_portfolio()
        if not portfolio[(portfolio["Ativo"] == ativo) & (portfolio["Status"] == "ABERTO")].empty:
            continue

        if len(portfolio[portfolio["Status"] == "ABERTO"]) >= MAX_POSICOES:
            print(f"   ⛔ Limite de {MAX_POSICOES} posições atingido no meio do ciclo.")
            break

        df = dfs.get(ativo)
        if df is None or df.empty:
            continue
            
        # --- FILTROS EXCLUSIVOS DE CRIPTO (v11) ---
        d_ind = calcular_indicadores(df, coluna_preco="close")
        ultima = d_ind.iloc[-1]

        if tipo == "Cripto":
            # Filtro SMA200 (com exceção RSI < 25)
            if pd.notna(ultima["SMA_200"]) and ultima["close"] < ultima["SMA_200"]:
                if pd.isna(ultima["RSI"]) or ultima["RSI"] >= 25:
                    print(f"   📉 {ativo} abaixo da SMA200 (RSI {ultima['RSI']:.1f}) — bloqueado")
                    continue
            
            # Filtro de Volume
            if pd.notna(ultima["Vol_Media_20"]) and ultima["Vol_Media_20"] > 0:
                if ultima["volume"] < ultima["Vol_Media_20"]:
                    print(f"   📊 {ativo} volume ({ultima['volume']:.0f}) abaixo da média ({ultima['Vol_Media_20']:.0f}) — bloqueado")
                    continue
            
            # Filtro Correlação BTC -> ETH
            if ativo == "ETH":
                df_btc = dfs.get("BTC")
                if df_btc is not None and not df_btc.empty:
                    d_btc = calcular_indicadores(df_btc, coluna_preco="close")
                    ult_btc = d_btc.iloc[-1]
                    if pd.notna(ult_btc["SMA_50"]) and pd.notna(ult_btc["SMA_50_slope"]):
                        if ult_btc["close"] < ult_btc["SMA_50"] and ult_btc["SMA_50_slope"] < 0:
                            print(f"   🔗 ETH bloqueado: BTC em tendência de baixa forte")
                            continue

        preco, alvo, stop, atr = calcular_alvo_stop(df, perfil=perfil, tipo=tipo)
        casas = _precisao(preco)

        # Kelly Criterion
        valor_kelly = calcular_kelly(score_ativo or 3, preco, alvo, stop)
        if valor_kelly <= 0:
            print(f"   ⚠️ {ativo} Kelly negativo — pulando.")
            continue
        valor_trade = min(valor_kelly * tamanho_pct, _saldo_disponivel())
        if valor_trade < KELLY_MIN_VALOR:
            print(f"   💰 Saldo insuficiente para {ativo}: R$ {valor_trade:.2f}")
            continue
        # Quantidade fracionária somente para criptomoedas.
        if tipo == "Cripto":
            qtd = round(valor_trade / preco, 8)
        else:
            qtd = int(valor_trade // preco)
        if qtd <= 0:
            print(f"   💰 Não é possível comprar 1 unidade de {ativo} com R$ {valor_trade:.2f}")
            continue
        valor_trade = qtd * preco
        if valor_trade > _saldo_disponivel() + 1e-8:
            continue

        # VaR
        var_novo = calcular_var_posicao(df, valor_trade)
        pode, var_atual, var_lim = var_permite_abrir(var_novo, dfs)
        if not pode:
            print(f"   🛡️ {ativo} bloqueado por VaR")
            continue

        # Correlação Geral
        port_atual = carregar_portfolio()
        abertas_atual = port_atual[port_atual["Status"] == "ABERTO"]
        bloqueado, motivo, _, _ = ativo_muito_correlacionado(ativo, df, abertas_atual, dfs)
        if bloqueado:
            print(f"   🔗 {ativo} bloqueado: {motivo}")
            continue

        print(f"   🟢 ABRINDO {ativo} @ {preco:.{casas}f} | "
              f"Alvo {alvo:.{casas}f} | Stop {stop:.{casas}f} | "
              f"💡 Kelly: R$ {valor_trade:.2f} | {perfil}")
        registrar_compra(ativo, tipo, round(preco, casas), qtd,
                         round(alvo, casas), round(stop, casas), perfil=perfil)

        lstm_pct = row.get("LSTM_variacao")
        lstm_tend = row.get("LSTM_tendencia") or ""
        alerta_compra(ativo, preco, alvo, stop, veredito, lstm_pct, lstm_tend,
                      perfil, estado_cb, valor_trade)
        novas.append(ativo)

    return novas
    
# ==========================================
# RELATÓRIO SEMANAL
# ==========================================
def gerar_relatorio_semanal():
    print("=" * 75)
    print("📊 RELATÓRIO SEMANAL — ROBÔ TRADER")
    print(f"📅 {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    print("=" * 75)

    agora = datetime.now()
    inicio_semana = agora - pd.Timedelta(days=7)

    portfolio = carregar_portfolio()

    if portfolio.empty:
        enviar_telegram("📊 *RELATÓRIO SEMANAL*\n\nSem trades registrados.")
        return

    portfolio["Data_Compra"] = pd.to_datetime(portfolio["Data_Compra"], errors="coerce")
    if "Data_Venda" in portfolio.columns:
        portfolio["Data_Venda"] = pd.to_datetime(portfolio["Data_Venda"], errors="coerce")

    fechadas = portfolio[portfolio["Status"] == "FECHADO"].copy()
    fechadas_semana = fechadas[fechadas["Data_Venda"] >= inicio_semana] if len(fechadas) else fechadas
    abertas_semana = portfolio[portfolio["Data_Compra"] >= inicio_semana]

    n_fechadas = len(fechadas_semana)
    n_abertas = len(abertas_semana)
    n_total_abertas = len(portfolio[portfolio["Status"] == "ABERTO"])

    if n_fechadas > 0:
        ganhos = fechadas_semana[fechadas_semana["Lucro_R$"] > 0]
        win_rate = len(ganhos) / n_fechadas * 100
        lucro_total = fechadas_semana["Lucro_R$"].sum()
        melhor = fechadas_semana.loc[fechadas_semana["Lucro_%"].idxmax()]
        pior = fechadas_semana.loc[fechadas_semana["Lucro_%"].idxmin()]
        motivos = fechadas_semana["Motivo"].fillna("").astype(str)
        stops = int(motivos.str.contains("Stop").sum())
        alvos = int(motivos.str.contains("Alvo").sum())
        reversoes = int(motivos.str.contains("Revers").sum())
    else:
        win_rate = 0
        lucro_total = 0
        melhor = pior = None
        stops = alvos = reversoes = 0

    msg = f"📊 *RELATÓRIO SEMANAL*\n"
    msg += f"📅 {inicio_semana.strftime('%d/%m')} a {agora.strftime('%d/%m/%Y')}\n\n"
    msg += f"📌 *Trades*\n"
    msg += f"• Abertos: {n_abertas}\n"
    msg += f"• Fechados: {n_fechadas}\n"
    msg += f"• Em carteira: {n_total_abertas}\n"

    if n_fechadas > 0:
        emoji_lucro = "✅" if lucro_total > 0 else "❌"
        msg += f"• Acerto: {win_rate:.1f}%\n"
        msg += f"• Lucro: {emoji_lucro} R$ {lucro_total:+,.2f}\n\n"
        msg += f"📊 *Saídas*\n"
        msg += f"• 🎯 Alvos: {alvos}\n"
        msg += f"• 🛑 Stops: {stops}\n"
        msg += f"• 🔴 Reversões: {reversoes}\n\n"
        if melhor is not None:
            msg += f"🏆 *Melhor*: {melhor['Ativo']} ({melhor['Lucro_%']:+.2f}%)\n"
        if pior is not None:
            msg += f"💔 *Pior*: {pior['Ativo']} ({pior['Lucro_%']:+.2f}%)\n"
    else:
        msg += "\n⚠️ Nenhum trade fechado no período.\n"

    msg += f"\n💡 *Aprendizado*\n"
    if n_fechadas == 0:
        msg += "• Semana de observação — mercado sem oportunidade clara.\n"
    elif win_rate < 30:
        msg += "• Acerto baixo — considerar apertar stops ou filtros.\n"
    elif win_rate > 60:
        msg += "• Acerto alto — estratégia funcionando bem.\n"
    else:
        msg += "• Acerto moderado — normal em mercado misto.\n"

    if n_fechadas >= 3 and stops > alvos:
        msg += "• Muitos stops — mercado volátil ou entradas prematuras.\n"
    if n_fechadas >= 3 and alvos > stops:
        msg += "• Alvos dominando — momentum favorável.\n"

    msg += f"\n⏰ {agora.strftime('%d/%m/%Y %H:%M')}"

    enviar_telegram(msg)
    print(msg)
    print("=" * 75)



# ==========================================
# V15 — PLANEJAMENTO ANTECIPADO (SOMENTE COMPRA)
# Informativo. Não altera decisões nem executa ordens.
# ==========================================
def monitorar_oportunidades_v15(tabela, dfs):
    if tabela is None or tabela.empty or not _tg_ok or _tg_pausado():
        print("🔭 V15: sem dados ou Telegram indisponível/pausado")
        return
    estado = _carregar_tg_state()
    planos = estado.setdefault("planos_v15", {})
    hoje = _agora_brt().strftime("%Y-%m-%d")
    enviados = 0
    for _, item in tabela.iterrows():
        ativo = str(item.get("Ativo", ""))
        df = dfs.get(ativo)
        if df is None or len(df) < 60:
            continue
        preco = pd.to_numeric(item.get("Preço"), errors="coerce")
        score = pd.to_numeric(item.get("Score"), errors="coerce")
        rsi = pd.to_numeric(item.get("RSI"), errors="coerce")
        if pd.isna(preco) or pd.isna(score) or pd.isna(rsi) or float(preco) <= 0:
            continue
        if not _e_cripto(ativo) and not _dentro_horario_mercado():
            continue
        d = calcular_indicadores(df)
        ultimo = d.iloc[-1]
        atr = pd.to_numeric(ultimo.get("ATR"), errors="coerce")
        sma9 = pd.to_numeric(ultimo.get("SMA_9"), errors="coerce")
        sma21 = pd.to_numeric(ultimo.get("SMA_21"), errors="coerce")
        if any(pd.isna(v) for v in (atr, sma9, sma21)) or float(atr) <= 0:
            continue
        preco, atr, sma9, sma21 = map(float, (preco, atr, sma9, sma21))
        minimo = SCORE_MIN_CRIPTO if _e_cripto(ativo) else SCORE_MIN_ACAO
        # Setup de recuperação: sobrevenda, ou score quase suficiente.
        observacao = (rsi <= 35) or (score >= minimo - 2)
        # Confirmação exige score e direção positiva; não basta tocar um preço.
        confirmado = score >= minimo and preco > sma9 and sma9 > sma21
        anterior = planos.get(ativo, {})
        status_ant = anterior.get("status")
        if not observacao and not confirmado:
            if status_ant in ("OBSERVACAO", "CONFIRMADO"):
                msg = (f"⚪ V15 — {ativo}: PLANO ENCERRADO\n"
                       f"Condições técnicas deixaram de atender aos critérios.\n"
                       f"Preço observado: R$ {preco:,.2f}\n"
                       "Nenhuma ordem executada.")
                if enviar_telegram_texto(msg):
                    planos[ativo] = {"status": "CANCELADO", "dia": hoje}
                    enviados += 1
            continue
        status = "CONFIRMADO" if confirmado else "OBSERVACAO"
        # Não reenviar o mesmo estado no mesmo dia. Transições são notificadas.
        if status_ant == status and anterior.get("dia") == hoje:
            continue
        gatilho = max(preco + 0.25 * atr, sma9 + 0.10 * atr)
        stop = gatilho - 2.0 * atr
        if stop <= 0:
            continue
        alvo = gatilho + 4.0 * atr
        lstm = pd.to_numeric(item.get("LSTM_variacao"), errors="coerce")
        lstm_txt = f"{float(lstm):+.1f}%" if pd.notna(lstm) else "indisponível"
        motivos = []
        if rsi <= 35:
            motivos.append(f"RSI {float(rsi):.1f} em sobrevenda/baixo")
        if score >= minimo - 2:
            motivos.append(f"score {int(score)} próximo do mínimo {minimo}")
        if preco > sma9:
            motivos.append("preço acima da média de 9 períodos")
        if not motivos:
            motivos.append("setup técnico em acompanhamento")
        titulo = "🟢 CONDIÇÕES TÉCNICAS CONFIRMADAS" if confirmado else "🟠 OPORTUNIDADE EM OBSERVAÇÃO"
        msg = (f"🔭 ROBÔ TRADER V15 — {ativo}\n{titulo}\n"
               "🧪 Plano informativo, NÃO é ordem de compra\n"
               f"🕒 {_agora_brt():%d/%m/%Y %H:%M} BRT\n"
               f"Preço observado: R$ {preco:,.2f}\n"
               f"Gatilho de referência: R$ {gatilho:,.2f}\n"
               f"Stop hipotético: R$ {stop:,.2f}\n"
               f"Alvo hipotético: R$ {alvo:,.2f} (2:1)\n"
               f"Motivos: {'; '.join(motivos)}\n"
               f"LSTM: {lstm_txt}; score: {int(score)} / mínimo {minimo}\n"
               "Confirmação exige score mínimo, preço acima SMA9 e SMA9 acima SMA21.\n"
               "⚠️ Gatilho é nível de referência, NÃO ordem limite nem previsão. "
               "Preço, stop e alvo precisam ser recalculados na próxima análise. "
               "Não operar automaticamente.")
        if enviar_telegram_texto(msg):
            planos[ativo] = {"status": status, "dia": hoje,
                            "gatilho": round(gatilho, 4), "preco": round(preco, 4)}
            enviados += 1
    # Retém estado pequeno, evitando crescimento ilimitado.
    if len(planos) > 100:
        for k in list(planos)[:-100]:
            del planos[k]
    if enviados:
        _salvar_tg_state(estado)
    print(f"🔭 V15: {enviados} alertas de planejamento enviados")

# ==========================================
# EXECUÇÃO PRINCIPAL
# ==========================================
def monitorar_v16(tabela, dfs):
    estado = _carregar_tg_state()
    planos = estado.setdefault('planos_v16', {})
    agora = datetime.now(timezone.utc)
    registros = []
    for _, row in tabela.iterrows():
        ativo = row['Ativo']; df = dfs.get(ativo)
        q = avaliar(df, row.get('Macro_Score',0), row.get('LSTM_variacao'), row.get('MTF',0))
        if q is None: continue
        preco = float(row['Preço']); minimo = SCORE_MIN_CRIPTO if _e_cripto(ativo) else SCORE_MIN_ACAO
        anterior = planos.get(ativo); status = 'SEM_PLANO'
        if anterior and anterior['status']=='OBSERVACAO':
            idade = (agora-datetime.fromisoformat(anterior['hora'])).total_seconds()/3600
            if preco<=anterior['stop'] or idade>=24 or q['qualidade']<50:
                status='CANCELADO'
            elif preco>=anterior['gatilho'] and q['qualidade']>=75 and row['Score']>=minimo and row.get('MTF',0)>0:
                status='CONFIRMADO' if preco<=anterior['gatilho']+.25*(anterior['gatilho']-anterior['stop']) else 'CANCELADO'
            else: status='OBSERVACAO'
            if status!='OBSERVACAO' and not _tg_pausado():
                if enviar_telegram_texto(f'V16 — {ativo}: {status}\nPreço observado R$ {preco:.2f}; gatilho original R$ {anterior["gatilho"]:.2f}\nQualidade experimental {q["qualidade"]}/100. Plano informativo, sem ordem.'):
                    anterior['status']=status; anterior['hora']=agora.isoformat()
        elif q['qualidade']>=75 and any(q['estrategias'].values()) and (not anterior or (agora-datetime.fromisoformat(anterior['hora'])).total_seconds()>=14400):
            status='OBSERVACAO'; estrategias=', '.join(k for k,v in q['estrategias'].items() if v)
            msg=(f'🔭 V16 — {ativo}: OPORTUNIDADE EM OBSERVAÇÃO\nQualidade experimental {q["qualidade"]}/100 (não é probabilidade)\nEstratégias: {estrategias}\nPreço R$ {preco:.2f}\nGatilho R$ {q["gatilho"]:.2f}\nStop R$ {q["stop"]:.2f}\nAlvo R$ {q["alvo"]:.2f}\nRisco/retorno estimado {q["rr"]:.2f}:1 após custo hipotético 0,3%\nADX {q["adx"]:.1f}; volume relativo {q["rvol"]:.2f}\nPontos: {q["fatores"]}\nAguardar gatilho original, score mínimo e MTF positivo. Expira em 24h. Sem ordem.')
            if not _tg_pausado() and enviar_telegram_texto(msg):
                planos[ativo]={k:q[k] for k in ('gatilho','stop','alvo')}; planos[ativo].update(status=status,hora=agora.isoformat())
        registros.append(dict(DataHora_UTC=agora.isoformat(),Ativo=ativo,Preco=preco,Qualidade=q['qualidade'],Status=status,**q['estrategias']))
    _salvar_tg_state(estado)
    if registros:
        path='pesquisa_v16.csv'; pd.DataFrame(registros).to_csv(path,mode='a',header=not os.path.exists(path),index=False)
    print(f'V16: {len(registros)} avaliações experimentais registradas')
    if _agora_brt().hour>=22 and estado.get('relatorio_v16')!=_agora_brt().strftime('%Y-%m-%d') and not _tg_pausado():
        port=carregar_portfolio(); fech=port[port.Status=='FECHADO']; bruto=pd.to_numeric(fech['Lucro_R$'],errors='coerce').sum(); custos=((pd.to_numeric(fech.Preco_Compra,errors='coerce')+pd.to_numeric(fech.Preco_Venda,errors='coerce'))*pd.to_numeric(fech.Qtd,errors='coerce')*.0015).sum()
        if enviar_telegram_texto(f'📊 V16 — relatório acumulado simulado\nFechadas: {len(fech)}\nResultado bruto R$ {bruto:.2f}\nCustos hipotéticos R$ {custos:.2f}\nLíquido estimado R$ {bruto-custos:.2f}\nNão inclui posições abertas nem tarifas reais.'):
            estado['relatorio_v16']=_agora_brt().strftime('%Y-%m-%d'); _salvar_tg_state(estado)


def main():
    try:
        _main_interno()
    except Exception as e:
        import traceback
        erro = traceback.format_exc()
        print(f"❌ ERRO NO ROBÔ: {e}")
        print(erro)
        msg = (
            f"🚨 *ERRO NO ROBÔ*\n\n"
            f"📅 {datetime.now().strftime('%d/%m/%Y %H:%M')}\n\n"
            f"```\n{erro[-400:]}\n```"
        )
        enviar_telegram(msg)
        raise


def _main_interno():
    # Radar contextual separado: falhas não interrompem os sinais.
    try:
        from radar_noticias import executar_radar
        executar_radar(enviar=lambda msg, markdown=False: enviar_telegram_texto(msg))
    except Exception as exc:
        print(f"📰 Radar indisponível: {type(exc).__name__}: {exc}")

    # Processa comandos do Telegram antes de tudo
    processar_comandos_telegram()

    print("=" * 75)
    print("🤖 ROBÔ TRADER — CICLO GITHUB ACTIONS (v17 - SIMULAÇÃO + PESQUISA)")
    print(f"📅 {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    print(f"⚙️ Perfil: {PERFIL_ATIVO}")
    print(f"🧠 LSTM: {'TREINAR + USAR' if TREINAR_LSTM else 'USAR SALVO (ou pular)'}")
    print(f"🎯 Trailing: ATR × ação/cripto")
    print(f"🔒 Ativos bloqueados: {', '.join(ATIVOS_BLOQUEADOS) if ATIVOS_BLOQUEADOS else 'Nenhum'}")
    print(f"📊 Score mín: Ação {SCORE_MIN_ACAO} | Cripto {SCORE_MIN_CRIPTO}")
    print(f"🪙 Criptos na Watchlist: {', '.join(CRIPTO_WATCHLIST)}")

    estado_cb, _, _, _ = verificar_circuit_breaker()
    print(f"🔌 Circuit breaker: {estado_cb.upper()}")
    print("=" * 75)

    print("\n🧠 Analisando ativos...\n")
    tabela, dfs = rodar_watchlist_completa(perfil=PERFIL_ATIVO)

    print("\n🔄 Verificando posições...\n")
    fechamentos = verificar_posicoes_abertas(tabela, dfs, perfil=PERFIL_ATIVO)

    print("\n🎯 Abrindo novas posições...\n")
    novas = []  # V17: carteira legada sem novas entradas durante pesquisa independente

    if not tabela.empty:
        salvar_analise(tabela if _dentro_horario_mercado() else tabela[tabela["Ativo"].isin(CRIPTO_WATCHLIST)])

    # Planejamento v15: alertas antecipados sem abrir ou alterar posições.
    try:
        pesquisa_v17(tabela, dfs, _dentro_horario_mercado(), CRIPTO_WATCHLIST, enviar_telegram_texto, _tg_pausado())
    except Exception as exc:
        print(f"⚠️ Planejamento v16 indisponível: {type(exc).__name__}: {exc}")

    # Resumo informativo independente dos alertas de operações reais/simuladas.
    try:
        enviar_resumo_mercado_v14(tabela, novas=novas, fechamentos=fechamentos)
    except Exception as exc:
        print(f"⚠️ Resumo v14 indisponível: {type(exc).__name__}: {exc}")

    print("\n" + "=" * 75)
    print("📊 SINAIS POR ATIVO")
    print("=" * 75)
    if not tabela.empty:
        cols = ["Ativo", "Preço", "RSI", "Score", "Veredito",
                "LSTM_variacao", "LSTM_tendencia", "Macro_Score", "MTF"]
        cols = [c for c in cols if c in tabela.columns]
        print(tabela[cols].to_string(index=False))
    else:
        print("Nenhum ativo analisado neste ciclo.")

    print("\n" + "=" * 75)
    print("💼 PORTFÓLIO")
    print("=" * 75)
    portfolio = carregar_portfolio()
    if portfolio.empty:
        print("Nenhuma operação registrada.")
    else:
        cols_p = ["Ativo", "Tipo", "Preco_Compra", "Alvo",
                  "Stop_Atual", "Preco_Venda", "Lucro_R$", "Lucro_%", "Status"]
        cols_p = [c for c in cols_p if c in portfolio.columns]
        print(portfolio[cols_p].to_string(index=False))

    print("\n" + "=" * 75)
    resumo_portfolio()
    print("=" * 75)
    print(f"🟢 Compras: {', '.join(novas) if novas else 'nenhuma'}")
    print(f"🔴 Vendas : {', '.join(fechamentos) if fechamentos else 'nenhuma'}")
    print("=" * 75)


# ==========================================
# BLOCO DE EXECUÇÃO
# ==========================================
if __name__ == "__main__":
    if os.environ.get("MODO_RELATORIO", "false").lower() == "true":
        gerar_relatorio_semanal()
    else:
        main()
