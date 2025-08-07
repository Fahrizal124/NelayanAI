import requests
from datetime import datetime, timezone, timedelta
import re

def get_time_period_from_question(question_text):
   """Deteksi periode waktu dari pertanyaan user"""
   txt = question_text.lower()
   
   time_keywords = {
       0: ["hari ini", "sekarang", "saat ini", "today", "skrg"],
       1: ["besok", "tomorrow", "esok", "hari esok"],
       2: ["lusa", "h+2", "2 hari", "hari kedua", "day after tomorrow"],
       3: ["h+3", "3 hari", "hari ketiga", "tiga hari lagi"]
   }
   
   for time_index, keywords in time_keywords.items():
       for keyword in keywords:
           if keyword in txt:
               return time_index
   
   return 0  # Default: hari ini

def detect_question_focus(question_text):
    """Deteksi fokus spesifik dari pertanyaan nelayan"""
    txt = question_text.lower()
    
    # Gelombang keywords
    wave_keywords = ["gelombang", "tinggi gelombang", "ombak", "wave", "tinggi laut"]
    if any(keyword in txt for keyword in wave_keywords):
        return "gelombang"
    
    # Angin keywords
    wind_keywords = ["angin", "kecepatan angin", "arah angin", "wind", "tiup", "bertiup"]
    if any(keyword in txt for keyword in wind_keywords):
        return "angin"
    
    # Keamanan/keselamatan keywords
    safety_keywords = ["aman", "bahaya", "melaut", "perahu", "kapal", "nelayan", "keselamatan", "risiko"]
    if any(keyword in txt for keyword in safety_keywords):
        return "keselamatan"
    
    # Cuaca umum keywords
    weather_keywords = ["cuaca", "kondisi", "prakiraan", "weather", "hujan", "cerah", "berawan"]
    if any(keyword in txt for keyword in weather_keywords):
        return "cuaca"
    
    return "umum"

def get_honest_data_for_period(user_question, forecast_data):
    """Mendapatkan data yang benar-benar sesuai dengan periode yang diminta"""
    now_utc = datetime.now(timezone.utc)
    now_wib = now_utc + timedelta(hours=7)
    today_wib = now_wib.date()
    
    requested_period = get_time_period_from_question(user_question)
    
    print(f"Current time WIB: {now_wib.strftime('%d %B %Y, %H:%M')}")
    print(f"Requested period: {requested_period}")
    
    # Tentukan tanggal target berdasarkan permintaan
    if requested_period == 0:  # hari ini
        target_date = today_wib
        period_name = "hari ini"
    elif requested_period == 1:  # besok
        target_date = today_wib + timedelta(days=1)
        period_name = "besok"
    elif requested_period == 2:  # lusa
        target_date = today_wib + timedelta(days=2)
        period_name = "lusa"
    elif requested_period == 3:  # H+3
        target_date = today_wib + timedelta(days=3)
        period_name = "H+3"
    
    print(f"Target date: {target_date} ({period_name})")
    
    # Cari data yang valid untuk tanggal target
    best_match = None
    best_coverage = 0
    
    for i, data in enumerate(forecast_data):
        valid_from = datetime.strptime(data["valid_from"], "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
        valid_to = datetime.strptime(data["valid_to"], "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
        
        valid_from_wib = valid_from + timedelta(hours=7)
        valid_to_wib = valid_to + timedelta(hours=7)
        
        print(f"Index {i}: {data['time_desc']} - {valid_from_wib.date()} to {valid_to_wib.date()}")
        
        # Hitung coverage untuk tanggal target
        coverage_start = max(valid_from_wib.date(), target_date)
        coverage_end = min(valid_to_wib.date(), target_date)
        
        if coverage_start <= coverage_end:
            # Ada overlap dengan tanggal target
            if coverage_start == target_date and coverage_end == target_date:
                # Full coverage untuk tanggal target
                coverage_hours = 24
            else:
                # Partial coverage, hitung jam
                if valid_from_wib.date() == target_date:
                    coverage_hours = min(24, (valid_to_wib - valid_from_wib).total_seconds() / 3600)
                elif valid_to_wib.date() == target_date:
                    coverage_hours = (valid_to_wib - datetime.combine(target_date, datetime.min.time()).replace(tzinfo=timezone.utc) + timedelta(hours=7)).total_seconds() / 3600
                else:
                    coverage_hours = 24
            
            print(f"  Coverage for {target_date}: {coverage_hours} hours")
            
            # Cek apakah data masih valid (belum expired)
            if now_utc < valid_to:
                if coverage_hours > best_coverage:
                    best_coverage = coverage_hours
                    best_match = (data, i, period_name)
                    print(f"  New best match: Index {i} with {coverage_hours} hours coverage")
    
    if best_match:
        data, index, period = best_match
        print(f"Selected data: Index {index} for {period}")
        return data, index, period, "valid"
    else:
        print(f"No valid data found for {period_name}")
        return None, -1, period_name, "not_available"

def get_bmkg_data_with_date_validation(user_question, region_url):
   """Ambil data BMKG dengan validasi tanggal yang jujur"""
   try:
       print(f"Fetching BMKG data for: {user_question}")
       resp = requests.get(region_url, timeout=15)
       
       if resp.status_code == 200:
           data = resp.json()
           forecast_data = data["data"]
           
           print(f"Total forecast periods available: {len(forecast_data)}")
           
           # Dapatkan data yang sesuai dengan periode yang diminta
           selected_data, index, period_name, status = get_honest_data_for_period(user_question, forecast_data)
           
           if status == "not_available":
               print(f"Data tidak tersedia untuk {period_name}")
               return None, data.get("issued", "Unknown"), -1
           
           # Update time_desc dengan periode yang benar
           selected_data["time_desc"] = period_name
           
           return selected_data, data.get("issued", "Unknown"), index
               
       else:
           print(f"BMKG API Error: Status {resp.status_code}")
           return None, None, 0
           
   except Exception as e:
       print(f"BMKG Error: {e}")
       return None, None, 0

def qwen_maritime_chat_with_context(user_question, bmkg_data, issued_time, time_index, client):
   """Chat dengan Qwen menggunakan smart response berdasarkan fokus pertanyaan"""
   try:
       if not bmkg_data:
           prompt = f"""Kamu Qwen, AI asisten cuaca maritim profesional untuk nelayan Indonesia di Selat Malaka Utara.

Situasi: Data BMKG untuk periode yang diminta tidak tersedia saat ini.
Pertanyaan nelayan: "{user_question}"

Berikan respons yang:
1. Jujur menjelaskan data tidak tersedia untuk periode tersebut
2. Sarankan periode alternatif yang tersedia (cek data besok/lusa)
3. Berikan tips umum keselamatan maritim
4. Gunakan bahasa Indonesia yang mudah dipahami nelayan
5. Maksimal 100 kata dengan emoji yang sesuai

Respons:"""
       else:
           # Deteksi fokus pertanyaan
           question_focus = detect_question_focus(user_question)
           
           # Extract semua data BMKG
           valid_from = bmkg_data.get('valid_from', 'N/A')
           valid_to = bmkg_data.get('valid_to', 'N/A')
           time_desc = bmkg_data.get('time_desc', 'N/A')
           weather = bmkg_data.get('weather', 'N/A')
           wave_desc = bmkg_data.get('wave_desc', 'N/A')
           wave_cat = bmkg_data.get('wave_cat', 'N/A')
           wind_speed_min = bmkg_data.get('wind_speed_min', 'N/A')
           wind_speed_max = bmkg_data.get('wind_speed_max', 'N/A')
           wind_from = bmkg_data.get('wind_from', 'N/A')
           wind_to = bmkg_data.get('wind_to', 'N/A')
           warning_desc = bmkg_data.get('warning_desc', 'Tidak ada peringatan khusus')
           weather_desc = bmkg_data.get('weather_desc', '')
           
           # Konversi waktu untuk konteks
           now_utc = datetime.now(timezone.utc)
           now_wib = now_utc + timedelta(hours=7)
           
           # Buat prompt berdasarkan fokus pertanyaan
           if question_focus == "gelombang":
               focus_instruction = """
FOKUS RESPONSE - GELOMBANG:
- Prioritaskan informasi gelombang (tinggi, kategori, peringatan)
- Berikan saran navigasi spesifik untuk kondisi gelombang
- Sebutkan ukuran perahu yang aman/tidak aman
- Rekomendasikan area perairan yang lebih aman
- Maksimal 120 kata, fokus praktis untuk nelayan"""
               
           elif question_focus == "angin":
               focus_instruction = """
FOKUS RESPONSE - ANGIN:
- Prioritaskan informasi angin (kecepatan, arah, perubahan)
- Jelaskan dampak angin terhadap perahu dan navigasi
- Berikan tips berlayar sesuai arah angin
- Prediksi apakah angin akan berubah
- Maksimal 120 kata, fokus praktis untuk nelayan"""
               
           elif question_focus == "keselamatan":
               focus_instruction = """
FOKUS RESPONSE - KESELAMATAN:
- Berikan analisis GO/NO-GO untuk melaut
- Prioritaskan aspek keselamatan dan risiko
- Rekomendasikan peralatan keselamatan yang perlu dibawa
- Saran waktu optimal untuk berlayar
- Maksimal 150 kata, fokus keputusan praktis"""
               
           elif question_focus == "cuaca":
               focus_instruction = """
FOKUS RESPONSE - CUACA UMUM:
- Berikan overview kondisi cuaca secara menyeluruh
- Jelaskan dampak kondisi cuaca terhadap aktivitas melaut
- Sertakan prediksi perubahan cuaca
- Berikan saran umum untuk nelayan
- Maksimal 140 kata, fokus informasi lengkap"""
               
           else:  # umum
               focus_instruction = """
FOKUS RESPONSE - UMUM:
- Berikan informasi yang paling relevan dengan pertanyaan
- Prioritaskan keselamatan nelayan
- Saran praktis sesuai kondisi
- Maksimal 130 kata, fokus efisien dan informatif"""
           
           prompt = f"""Kamu adalah Qwen, AI asisten cuaca maritim profesional untuk nelayan Indonesia di Selat Malaka Utara.

DATA CUACA MARITIM BMKG RESMI:
📅 Publikasi: {issued_time}
⏰ Periode: {time_desc}
📋 Berlaku: {valid_from} - {valid_to}
🕐 Sekarang: {now_wib.strftime('%d %B %Y, %H:%M WIB')}

KONDISI MARITIM:
🌤️ Cuaca: {weather}
📝 Detail: {weather_desc}
🌊 Gelombang: {wave_desc} ({wave_cat})
💨 Angin: {wind_speed_min}-{wind_speed_max} knot, {wind_from} → {wind_to}
⚠️ Peringatan: {warning_desc}

PERTANYAAN NELAYAN: "{user_question}"
FOKUS TERDETEKSI: {question_focus.upper()}

{focus_instruction}

WAJIB DIPATUHI:
1. Jawab sesuai fokus pertanyaan - jangan generic
2. Gunakan data BMKG yang akurat untuk periode {time_desc}
3. Prioritaskan keselamatan nelayan dalam setiap saran
4. Bahasa Indonesia mudah dipahami, hindari jargon teknis
5. Gunakan emoji relevan untuk clarity
6. JANGAN memberikan informasi yang tidak ditanya
7. Berikan saran praktis yang dapat ditindaklanjuti

ANALISIS DAN JAWABAN:"""

       # Call Qwen API
       completion = client.chat.completions.create(
           model="Qwen/Qwen3-235B-A22B-Instruct-2507",
           messages=[
               {
                   "role": "user", 
                   "content": prompt
               }
           ],
           max_tokens=250,
           temperature=0.7
       )
       
       ai_response = completion.choices[0].message.content
       
       # Clean response
       if "ANALISIS DAN JAWABAN:" in ai_response:
           ai_response = ai_response.split("ANALISIS DAN JAWABAN:")[-1].strip()
       
       return ai_response
       
   except Exception as e:
       print(f"Qwen API Error: {e}")
       return "Maaf, sistem AI sedang mengalami gangguan. Untuk keselamatan, cek kondisi cuaca secara visual dan hindari melaut jika ragu. 🤖⚡"