import requests
import time
from datetime import datetime
import json
import os
import threading
from dotenv import load_dotenv
import gradio as gr

# Cargamos variables de entorno (para local)
load_dotenv()

# ==================== CONFIGURACIÓN ====================
THRESHOLD_PERCENT = float(os.getenv("THRESHOLD_PERCENT", 10.0))
REFRESH_SECONDS = int(os.getenv("REFRESH_SECONDS", 300))
BINANCE_FAPI = "https://fapi.binance.com/fapi/v1"

# --- BLACKLIST ---
BLACKLIST = {"EPTUSDT", "YALAUSDT", "42USDT", "CHESSUSDT", "COMMONUSDT","RVVUSDT","BSWUSDT", "PORT3USDT","ALPHAUSDT","MEMEFIUSDT","VVVUSDT","NEIROETHUSDT",
    "ALPACAUSDT","BNXUSDT","OCEANUSDT"}

# --- TELEGRAM ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# --- API KEYS ---
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "arcee-ai/trinity-large-preview:free")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

log_messages: list[str] = []

def add_log(msg):
    global log_messages
    timestamp = datetime.now().strftime("%H:%M:%S")
    full_msg = f"[{timestamp}] {msg}"
    print(full_msg)
    log_messages.append(full_msg)
    # Mantener solo los últimos 50 logs
    if len(log_messages) > 50:
        log_messages.pop(0)

def send_telegram(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        add_log("⚠️ Error: Faltan las llaves de Telegram.")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "Markdown"
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        add_log(f"❌ Error Telegram: {e}")

def get_all_tickers():
    try:
        r = requests.get(f"{BINANCE_FAPI}/ticker/24hr")
        return r.json()
    except Exception as e:
        add_log(f"Error Binance Tickers: {e}")
        return []

def get_funding_history(symbol, limit=2):
    try:
        r = requests.get(f"{BINANCE_FAPI}/fundingRate", params={"symbol": symbol, "limit": limit})
        return r.json()
    except Exception as e:
        add_log(f"Error Funding Hist: {e}")
        return []

def ask_ai_for_analysis(coin_data):
    if not OPENROUTER_API_KEY:
        return "⚠️ Error: Falta OPENROUTER_API_KEY."

    prompt = f"""
Eres una ballena de cripto en Binance Futures.
Analiza esta moneda que cumple: cambio 24h > {THRESHOLD_PERCENT}% y funding bajando.

Datos actuales:
- Símbolo: {coin_data['symbol']}
- Cambio 24h: +{coin_data['change_24h']:.2f}%
- Funding actual: {coin_data['current_funding']:.4f}%
- Funding anterior: {coin_data['previous_funding']:.4f}%
- Precio: ${coin_data['price']:.6f}
- Volumen 24h: ${coin_data['volume']/1_000_000:.1f}M USDT

Haz un análisis completo estilo ballena:
- Por qué apilar (razón narrativa + funding)
- Señal: posición, entrada, apalancamiento recomendado, targets, stop loss, risk/reward, tiempo estimado
- Riesgos como ballena real
- Usa emojis
- Usa Negrita
- No uses #
- Se ordenado

Responde directo, agresivo y profesional.
"""
    headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": OPENROUTER_MODEL,
        "messages": [
            {"role": "system", "content": "Eres una ballena agresiva y experimentada en cripto futures."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.7,
        "max_tokens": 800
    }
    try:
        r = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=30)
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"]
        return f"Error AI API: {r.status_code}"
    except Exception as e:
        return f"Excepción AI: {str(e)}"

def worker():
    add_log("🐳 Ballena Bot Iniciado en Segundo Plano")
    while True:
        try:
            tickers = get_all_tickers()
            if not isinstance(tickers, list):
                time.sleep(REFRESH_SECONDS)
                continue
                
            candidates = []
            for t in tickers:
                if not isinstance(t, dict) or 'symbol' not in t or not t['symbol'].endswith('USDT') or t['symbol'] in BLACKLIST:
                    continue
                
                change = float(t['priceChangePercent'])
                if change <= THRESHOLD_PERCENT:
                    continue
                
                symbol = t['symbol']
                funding_hist = get_funding_history(symbol)
                if len(funding_hist) < 2:
                    continue
                
                current_f = float(funding_hist[0]['fundingRate'])
                prev_f = float(funding_hist[1]['fundingRate'])
                
                if current_f < prev_f:
                    candidates.append({
                        'symbol': symbol,
                        'change_24h': change,
                        'current_funding': current_f * 100,
                        'previous_funding': prev_f * 100,
                        'price': float(t['lastPrice']),
                        'volume': float(t['quoteVolume'])
                    })

            if candidates:
                candidates.sort(key=lambda x: x['change_24h'], reverse=True)
                for i in range(min(3, len(candidates))):
                    coin = candidates[i]
                    add_log(f"🚀 Detectada: {coin['symbol']}")
                    analysis = ask_ai_for_analysis(coin)
                    msg = f"🐋 *WHALE HUNTER ALERT*\n\n🚀 *MONEDA:* {coin['symbol']}\n📊 *Cambio 24h:* +{coin['change_24h']:.2f}%\n💰 *Funding:* {coin['current_funding']:.4f}% (Bajando)\n\n{analysis}"
                    send_telegram(msg)
                    add_log(f"✅ Alerta enviada: {coin['symbol']}")
            else:
                add_log("Sincronizado. Ninguna moneda cumple filtro.")

        except Exception as e:
            add_log(f"Error en loop: {e}")
        
        time.sleep(REFRESH_SECONDS)

# Lanzar el hilo del bot
threading.Thread(target=worker, daemon=True).start()

# Interfaz de Gradio
with gr.Blocks(title="Whale Hunter Bot") as demo:
    gr.Markdown("# 🐳 Whale Hunter Bot")
    gr.Markdown("Este bot escanea Binance Futures y envía alertas a Telegram.")
    
    with gr.Row():
        status = gr.Textbox(label="Estado del Bot", value="Ejecutándose 24/7", interactive=False)
        refresh_btn = gr.Button("Actualizar Logs")
    
    logs = gr.TextArea(label="Últimos Eventos", value="\n".join(log_messages), interactive=False, lines=15)
    
    def get_logs():
        return "\n".join(reversed(log_messages)) # Invertir para ver lo más reciente arriba

    refresh_btn.click(get_logs, outputs=logs)
    demo.load(get_logs, outputs=logs)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
