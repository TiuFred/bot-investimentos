# WhatsApp Daily Stocks Bot — PRO

Bot diário que envia **WhatsApp** com:
- Resumo do portfólio (P/L por papel e total, alocação %)
- Variação do dia e desde a compra
- **Alertas** por ticker (preço-alvo, queda/alta no dia)
- **Sinais 52 semanas** (perto da máxima/mínima)
- **Benchmarks** (Ibovespa `^BVSP`, S&P 500 `^GSPC`) e comparação do dia
- **Resumo semanal** (toda **sexta** inclui P/L na semana)
- Multi-moeda: preço de compra pode ser **BRL** ou **USD** (coluna `buy_ccy`)
- Robusto: fallbacks de preço, arredondamentos e limites para mensagens longas

Tecnologias: Python + Yahoo Finance + Twilio + GitHub Actions.

---

## Passo a passo

1) **Twilio WhatsApp**  
Crie conta e ative o Sandbox. Guarde:
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- Número do Sandbox/aprovado para `TWILIO_WHATSAPP_FROM` (formato `whatsapp:+14155238886`).
- No seu WhatsApp, entre no sandbox conforme instruções da Twilio.

2) **GitHub**  
Suba estes arquivos numa repo sua.

3) **Secrets (Settings → Secrets → Actions)**  
Crie:
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_WHATSAPP_FROM` (ex.: `whatsapp:+14155238886`)
- `WHATSAPP_TO` (ex.: `whatsapp:+55119XXXXXXXX`)

4) **Edite a carteira `app/portfolio.csv`**

| ticker   | qty | buy_price | buy_ccy | note        | alert_up | alert_down | alert_day_pct |
|----------|-----|-----------|---------|-------------|----------|------------|----------------|
| PETR4.SA | 100 | 36.20     | BRL     | Petrobras   | 40.00    | 30.00      | 3              |
| VALE3.SA | 50  | 64.00     | BRL     | Vale        |          |            | 4              |
| AAPL     | 10  | 175.00    | USD     | Apple Inc   | 210      | 160        | 2.5            |

- `buy_ccy`: **BRL** para ações `.SA`, **USD** para EUA.
- `alert_up` / `alert_down`: dispara aviso se preço atual cruza esses níveis (na moeda do **ticker**).  
- `alert_day_pct`: alerta se variação % do dia ≥ valor.

5) **Config (opcional) `app/config.yaml`**
```yaml
base_currency: BRL
timezone: America/Sao_Paulo
benchmarks:
  - ^BVSP
  - ^GSPC
max_lines_per_section: 12
max_message_chars: 4000
show_sections:
  allocation: true
  signals_52w: true
  alerts: true
  benchmarks: true
  weekly: true
```

6) **Agendamento**  
`.github/workflows/daily.yml` roda **todo dia 09:00 (America/Sao_Paulo)** (cron em UTC).

7) **Rodar local (opcional)**
```bash
pip install -r app/requirements.txt
export TWILIO_ACCOUNT_SID=...
export TWILIO_AUTH_TOKEN=...
export TWILIO_WHATSAPP_FROM='whatsapp:+14155238886'
export WHATSAPP_TO='whatsapp:+5511999999999'
python app/bot.py
```

---

## Dicas
- Comece com poucos tickers e valide os alertas.
- Para outras moedas, amplie `FX_MAP` em `bot.py`.
- WhatsApp fora do sandbox exige aprovação de remetente/modelos na Twilio.
