import os
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
import pytz, math, yaml
from twilio.rest import Client

# ---------------- Helpers de formato ----------------
def fmt_money_brl(v: float) -> str:
    return f"R${v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def fmt_money(v: float, ccy: str) -> str:
    if ccy == "BRL":
        return fmt_money_brl(v)
    elif ccy == "USD":
        return f"${v:,.2f}"
    else:
        return f"{ccy} {v:,.2f}"

def pct(x):
    return f"{x:+.2f}%"

# ---------------- Config ----------------
ROOT = os.path.dirname(__file__)
CFG_PATH = os.path.join(ROOT, "config.yaml")
DEFAULT_CFG = {
    "base_currency": "BRL",
    "timezone": "America/Sao_Paulo",
    "benchmarks": ["^BVSP", "^GSPC"],
    "max_lines_per_section": 12,
    "max_message_chars": 4000,
    "show_sections": {
        "allocation": True,
        "signals_52w": True,
        "alerts": True,
        "benchmarks": True,
        "weekly": True,
    },
}

def load_cfg():
    if os.path.exists(CFG_PATH):
        with open(CFG_PATH, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        # merge shallow
        cfg = DEFAULT_CFG.copy()
        cfg.update(data)
        if "show_sections" in data:
            cfg["show_sections"].update(data["show_sections"] or {})
        return cfg
    return DEFAULT_CFG

CFG = load_cfg()
TIMEZONE = CFG["timezone"]
BASE_CCY = CFG["base_currency"]

# FX suportado
FX_MAP = {
    ("USD", "BRL"): "USDBRL=X",
    ("BRL", "BRL"): None,
}

def now_tz():
    return datetime.now(pytz.timezone(TIMEZONE))

def yahoo_last_price(ticker: str):
    t = yf.Ticker(ticker)
    info = t.fast_info
    last = info.get("last_price")
    ccy = info.get("currency")
    prev_close = info.get("previous_close")
    if last is None:
        hist = t.history(period="1d")
        if hist.empty:
            raise RuntimeError(f"Sem dados: {ticker}")
        last = float(hist["Close"].iloc[-1])
        if prev_close is None:
            prev_close = float(hist["Close"].iloc[-2]) if len(hist) > 1 else last
        if ccy is None:
            ccy = "BRL" if ticker.endswith(".SA") else "USD"
    return float(last), ccy, (float(prev_close) if prev_close is not None else None)

def yahoo_hist_close(ticker: str, period="5d"):
    t = yf.Ticker(ticker)
    h = t.history(period=period)
    return h["Close"] if not h.empty else None

def get_fx(src: str, dst: str) -> float:
    if (src, dst) not in FX_MAP:
        if src == dst:
            return 1.0
        raise ValueError(f"FX {src}->{dst} não suportado. Amplie FX_MAP.")
    pair = FX_MAP[(src, dst)]
    if pair is None:
        return 1.0
    t = yf.Ticker(pair)
    price = t.fast_info.get("last_price")
    if price is None:
        hist = t.history(period="1d")
        if hist.empty:
            raise RuntimeError(f"Sem preço FX {pair}")
        price = float(hist["Close"].iloc[-1])
    return float(price)

# ----------------- Core ------------------
def load_portfolio():
    df = pd.read_csv(os.path.join(ROOT, "portfolio.csv"))
    df["ticker"] = df["ticker"].astype(str).str.strip()
    df["qty"] = df["qty"].astype(float)
    df["buy_price"] = df["buy_price"].astype(float)
    df["buy_ccy"] = df["buy_ccy"].astype(str).str.upper()
    for col in ["note","alert_up","alert_down","alert_day_pct"]:
        if col not in df.columns:
            df[col] = np.nan
    return df

def section_header(txt):
    return f"*{txt}*"

def build_message():
    df = load_portfolio()
    lines = []

    total_cost_brl = 0.0
    total_mkt_brl = 0.0
    alloc_rows = []
    alerts_rows = []
    signals_rows = []

    for _, r in df.iterrows():
        tk = r["ticker"]
        qty = float(r["qty"])
        buy_price = float(r["buy_price"])
        buy_ccy = r["buy_ccy"]
        note = str(r.get("note") or "")
        alert_up = r.get("alert_up")
        alert_down = r.get("alert_down")
        alert_day_pct = r.get("alert_day_pct")

        last, quote_ccy, prev_close = yahoo_last_price(tk)

        # variação do dia (%)
        day_pct = None
        if prev_close and prev_close != 0:
            day_pct = (last / prev_close - 1.0) * 100.0

        # FX para BRL
        rate_buy_brl = get_fx(buy_ccy, "BRL")
        rate_quote_brl = get_fx(quote_ccy, "BRL")

        cost_brl = qty * buy_price * rate_buy_brl
        mkt_brl = qty * last * rate_quote_brl
        pl_brl = mkt_brl - cost_brl
        pl_pct = (pl_brl / cost_brl * 100.0) if cost_brl else 0.0

        total_cost_brl += cost_brl
        total_mkt_brl += mkt_brl

        # 52 semanas sinais
        hist_1y = yf.Ticker(tk).history(period="1y")
        sig = None
        if not hist_1y.empty:
            hi = float(hist_1y["High"].max())
            lo = float(hist_1y["Low"].min())
            if hi > 0 and lo < hi:
                dist_hi = (hi - last) / hi * 100.0
                dist_lo = (last - lo) / lo * 100.0
                # perto = a 3% da máx/mín
                if dist_hi <= 3:
                    sig = f"🔺 {tk} a {dist_hi:.1f}% da máxima 52s ({fmt_money(last, 'BRL' if quote_ccy=='BRL' else 'USD')})"
                elif dist_lo <= 3:
                    sig = f"🔻 {tk} a {dist_lo:.1f}% da mínima 52s ({fmt_money(last, 'BRL' if quote_ccy=='BRL' else 'USD')})"

        # linha de posição
        line = (
            f"• {tk}{' - ' + note if note else ''}\n"
            f"  Preço: {fmt_money(last, 'BRL' if quote_ccy=='BRL' else 'USD')} ({quote_ccy})"
        )
        if day_pct is not None:
            line += f" | Dia: {pct(day_pct)}"
        line += f"\n  Qtde: {qty:.0f} | P/L: {fmt_money_brl(pl_brl)} ({pl_pct:+.2f}%)"
        lines.append(line)

        alloc_rows.append((tk, mkt_brl))
        if sig:
            signals_rows.append(sig)

        # alertas
        alerts_for_tk = []
        if pd.notna(alert_up) and last >= float(alert_up):
            alerts_for_tk.append(f"⬆️ {tk} >= alvo {float(alert_up)} ({quote_ccy})")
        if pd.notna(alert_down) and last <= float(alert_down):
            alerts_for_tk.append(f"⬇️ {tk} <= piso {float(alert_down)} ({quote_ccy})")
        if pd.notna(alert_day_pct) and day_pct is not None and abs(day_pct) >= float(alert_day_pct):
            alerts_for_tk.append(f"📉/📈 {tk} variação no dia {day_pct:+.2f}% ≥ {float(alert_day_pct)}%")
        if alerts_for_tk:
            alerts_rows.extend(alerts_for_tk)

    # totais
    total_pl_brl = total_mkt_brl - total_cost_brl
    total_pl_pct = (total_pl_brl / total_cost_brl * 100.0) if total_cost_brl else 0.0

    tz = pytz.timezone(TIMEZONE)
    now_str = datetime.now(tz).strftime("%Y-%m-%d %H:%M")

    msg_parts = []
    msg_parts.append(f"📈 *Resumo diário do portfólio* — {now_str} ({TIMEZONE})")
    msg_parts.append("\n".join(lines))

    # alocação
    if CFG["show_sections"]["allocation"] and total_mkt_brl > 0:
        alloc_rows.sort(key=lambda x: x[1], reverse=True)
        alloc_lines = []
        for tk, val in alloc_rows[:CFG["max_lines_per_section"]]:
            alloc_lines.append(f"• {tk}: {fmt_money_brl(val)} ({(val/total_mkt_brl)*100:.1f}%)")
        msg_parts.append(section_header("Alocação por ativo"))
        msg_parts.append("\n".join(alloc_lines))

    # sinais 52s
    if CFG["show_sections"]["signals_52w"] and signals_rows:
        msg_parts.append(section_header("Sinais 52 semanas"))
        msg_parts.append("\n".join(signals_rows[:CFG["max_lines_per_section"]]))

    # benchmarks
    if CFG["show_sections"]["benchmarks"]:
        b_lines = []
        for b in CFG.get("benchmarks", []):
            try:
                last, ccy, prev = yahoo_last_price(b)
                d = (last/prev - 1.0)*100 if prev else 0.0
                b_lines.append(f"• {b}: {pct(d)} no dia")
            except Exception as e:
                b_lines.append(f"• {b}: n/d")
        if b_lines:
            msg_parts.append(section_header("Benchmarks"))
            msg_parts.append("\n".join(b_lines))

    # totais
    msg_parts.append(section_header("Totais"))
    msg_parts.append(
        f"Investido: {fmt_money_brl(total_cost_brl)}\n"
        f"Mercado: {fmt_money_brl(total_mkt_brl)}\n"
        f"P/L: *{fmt_money_brl(total_pl_brl)}* ({total_pl_pct:+.2f}%)"
    )

    # semanal (se sexta)
    if CFG["show_sections"]["weekly"] and now_tz().weekday() == 4:  # 4 = sexta
        # aproximação: P/L de cada papel com base em close 5d atrás
        weekly_pl = 0.0
        for _, r in df.iterrows():
            tk = r["ticker"]; qty = float(r["qty"])
            buy_ccy = str(r["buy_ccy"]).upper()
            last, quote_ccy, _ = yahoo_last_price(tk)
            rate_quote_brl = get_fx(quote_ccy, "BRL")
            hist = yahoo_hist_close(tk, period="5d")
            if hist is not None and len(hist) >= 2:
                first = float(hist.iloc[0])
                weekly_pl += qty * (last - first) * rate_quote_brl
        msg_parts.append(section_header("Resumo semanal (aprox.)"))
        msg_parts.append(f"P/L na semana: {fmt_money_brl(weekly_pl)}")

    msg_parts.append("_Enviado automaticamente._")

    # junta e corta se muito grande
    msg = "\n\n".join([p for p in msg_parts if p.strip()])
    if len(msg) > CFG["max_message_chars"]:
        msg = msg[: CFG["max_message_chars"] - 50] + "\n\n...(mensagem truncada)"

    return msg

def send_whatsapp(body: str):
    acct = os.environ.get("TWILIO_ACCOUNT_SID")
    token = os.environ.get("TWILIO_AUTH_TOKEN")
    wa_from = os.environ.get("TWILIO_WHATSAPP_FROM")
    wa_to = os.environ.get("WHATSAPP_TO")
    if not all([acct, token, wa_from, wa_to]):
        raise RuntimeError("Faltam variáveis de ambiente Twilio/WhatsApp.")
    client = Client(acct, token)
    client.messages.create(body=body, from_=wa_from, to=wa_to)

def main():
    try:
        msg = build_message()
        send_whatsapp(msg)
        print("Mensagem enviada.")
    except Exception as e:
        # Tenta enviar um erro por WhatsApp (se possível)
        try:
            send_whatsapp(f"⚠️ Bot Stocks: erro ao rodar: {e}")
        except Exception:
            pass
        raise

if __name__ == "__main__":
    main()
