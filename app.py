import requests
import json
import os
from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
from dotenv import load_dotenv
from huggingface_hub import InferenceClient
from datetime import datetime, timezone

from utils import get_time_period_from_question, get_bmkg_data_with_date_validation, qwen_maritime_chat_with_context

load_dotenv()
app = Flask(__name__)

# Initialize Qwen client
client = InferenceClient(
   provider="together",
   api_key=os.environ["HF_TOKEN"],
)

# BMKG region
REGION = {
   "code": "A.02", 
   "name": "Selat Malaka bagian utara",
   "url": "https://peta-maritim.bmkg.go.id/public_api/perairan/A.02_Selat%20Malaka%20bagian%20utara.json"
}

@app.route('/whatsapp', methods=['POST'])
def whatsapp():
   """Handle incoming WhatsApp messages dengan full context validation"""
   print("=== WEBHOOK DIPANGGIL ===")
   
   incoming_msg = request.values.get('Body', '').strip()
   print(f"Pesan masuk: '{incoming_msg}'")
   
   resp = MessagingResponse()
   msg = resp.message()
   
   if not incoming_msg:
       welcome_response = """🌊 Halo! Saya Qwen, AI asisten cuaca maritim untuk Selat Malaka Utara.

Saya bisa memberikan prakiraan cuaca laut berdasarkan data BMKG terbaru untuk periode:
- Hari ini
- Besok  
- Lusa (H+2)
- H+3

Contoh pertanyaan:
- "Cuaca hari ini gimana?"
- "Aman melaut besok?"
- "Gelombang lusa tinggi tidak?"
- "Ada peringatan cuaca H+3?"

Tanya apa saja tentang kondisi maritim! 🛥️⚓"""
       
       msg.body(welcome_response)
   else:
       try:
           # Ambil data BMKG dengan validasi periode dan tanggal
           bmkg_data, issued_time, time_index = get_bmkg_data_with_date_validation(incoming_msg, REGION["url"])
           print(f"BMKG data retrieved: {bmkg_data is not None}")
           
           # Generate AI response dengan full context
           ai_response = qwen_maritime_chat_with_context(incoming_msg, bmkg_data, issued_time, time_index, client)
           
           # Format final response
           if bmkg_data:
               time_desc = bmkg_data.get('time_desc', 'N/A')
               final_response = ai_response + f"\n\n📡 Data BMKG ({time_desc}) • 🤖 Qwen AI"
           else:
               final_response = ai_response + "\n\n🤖 Qwen AI Assistant"
           
           msg.body(final_response)
           
       except Exception as e:
           print(f"General Error: {e}")
           error_msg = "Maaf, sistem sedang mengalami gangguan teknis. Mohon coba lagi dalam beberapa menit! 🔧🙏"
           msg.body(error_msg)
   
   print("=== RESPONSE DIKIRIM ===")
   return str(resp)

@app.route('/')
def home():
   return """
   <h1>🤖 Qwen AI Maritime Assistant</h1>
   <p>🌊 Asisten Cuaca Maritim untuk Nelayan Indonesia</p>
   <p>📍 Area: Selat Malaka Utara</p>
   <p>📡 Data: BMKG Real-time</p>
   <p>🤖 AI: Qwen 3-235B-A22B-Instruct</p>
   <p>✅ Status: Active & Ready</p>
   """

@app.route('/test')
def test():
   """Test endpoint untuk development"""
   try:
       # Test dengan pertanyaan sample
       test_questions = ["cuaca hari ini", "aman melaut besok", "gelombang lusa"]
       results = {}
       
       for question in test_questions:
           bmkg_data, issued_time, time_index = get_bmkg_data_with_date_validation(question, REGION["url"])
           ai_response = qwen_maritime_chat_with_context(question, bmkg_data, issued_time, time_index, client)
           
           results[question] = {
               "bmkg_available": bmkg_data is not None,
               "time_index": time_index,
               "time_desc": bmkg_data.get('time_desc') if bmkg_data else "N/A",
               "ai_response_length": len(ai_response),
               "sample_data": {
                   "weather": bmkg_data.get("weather") if bmkg_data else "N/A",
                   "wave": bmkg_data.get("wave_desc") if bmkg_data else "N/A",
                   "wind": f"{bmkg_data.get('wind_speed_min')}-{bmkg_data.get('wind_speed_max')} knot" if bmkg_data else "N/A"
               }
           }
       
       return {
           "status": "success",
           "region": REGION["name"],
           "hf_token_available": bool(os.environ.get("HF_TOKEN")),
           "test_results": results
       }
       
   except Exception as e:
       return {
           "status": "error", 
           "message": str(e)
       }

@app.route('/bmkg-raw')
def bmkg_raw():
   """Endpoint untuk lihat raw data BMKG"""
   try:
       resp = requests.get(REGION["url"], timeout=10)
       if resp.status_code == 200:
           return resp.json()
       else:
           return {"error": f"BMKG API returned status {resp.status_code}"}
   except Exception as e:
       return {"error": str(e)}

if __name__ == '__main__':
   print("🌊 Starting Qwen AI Maritime Assistant")
   print(f"📍 Region: {REGION['name']}")
   print(f"🔑 HF Token: {'✅ Available' if os.environ.get('HF_TOKEN') else '❌ Missing'}")
   print("📡 BMKG API: Connecting...")
   print("🤖 Qwen AI: InferenceClient Mode")
   print("💬 WhatsApp Bot: Ready for maritime intelligence!")
   print("⚓ Serving Indonesian fishermen with real-time maritime data")

   app.run(debug=True, port=5555)