from flask import Flask, render_template, request, jsonify
import pandas as pd
import difflib
import os
import sqlite3
import random
from deep_translator import GoogleTranslator
import threading
import webview
import re
import requests
import time
from plyer import notification
import keyboard
import pystray
from PIL import Image, ImageDraw
import sys

app = Flask(__name__)
WORD_DATA = {}
DB_FILE = "user_data.db"
WINDOW = None

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, word TEXT, timestamp DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    c.execute('''CREATE TABLE IF NOT EXISTS favorites (id INTEGER PRIMARY KEY, word TEXT)''')
    conn.commit()
    conn.close()

def load_data():
    global WORD_DATA
    file_path = "vocabulary.csv"
    if not os.path.exists(file_path):
        print(f"❌ Error: {file_path} not found.")
        return

    print("🤖 Loading vocabulary database...")
    try:
        df = pd.read_csv(file_path, low_memory=False)
        df['word'] = df['word'].astype(str).str.lower()

        for _, row in df.iterrows():
            word = row['word']
            wordtype = row.get('wordtype', '')
            definition = row.get('definition', '')
            entry = f"({wordtype}) {definition}" if pd.notna(wordtype) and str(wordtype).strip() else str(definition)

            if word not in WORD_DATA:
                WORD_DATA[word] = [entry]
            else:
                WORD_DATA[word].append(entry)

        print(f"✅ Loaded {len(WORD_DATA)} words successfully.")
    except Exception as e:
        print(f"❌ Error loading CSV: {e}")

def add_history(word):
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("INSERT INTO history (word) VALUES (?)", (word,))
        conn.commit()
        conn.close()
    except:
        pass

def extract_intent(query):
    # Strip common conversational phrases
    patterns = [
        r"^what is the meaning of\s+",
        r"^what does\s+(.*)\s+mean\s*",
        r"^meaning of\s+",
        r"^define\s+",
        r"^tell me about\s+",
        r"^what is\s+",
        r"^who is\s+"
    ]
    query = query.lower().strip(' ?.!').replace('"', '').replace("'", '')
    for p in patterns:
        match = re.search(p, query)
        if match:
            if match.groups():
                return match.group(1).strip()
            return re.sub(p, '', query).strip()
    return query

def fetch_extra_data(word):
    # Fetch synonyms, antonyms, examples from Dictionary API
    synonyms, antonyms, examples = [], [], []
    try:
        r = requests.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{word}", timeout=3)
        if r.status_code == 200:
            data = r.json()[0]
            for meaning in data.get('meanings', []):
                synonyms.extend(meaning.get('synonyms', []))
                antonyms.extend(meaning.get('antonyms', []))
                for def_ in meaning.get('definitions', []):
                    if 'example' in def_:
                        examples.append(def_['example'])
    except:
        pass
    return list(set(synonyms))[:5], list(set(antonyms))[:5], list(set(examples))[:2]


# Initialize DB and Data
init_db()
load_data()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/wordcount')
def wordcount():
    return jsonify({"count": len(WORD_DATA)})

@app.route('/search', methods=['POST'])
def search():
    raw_query = request.json.get('word', '').strip()
    if not raw_query:
        return jsonify({"status": "error", "message": "Empty query"})

    query = extract_intent(raw_query)

    if query in WORD_DATA:
        add_history(query)
        # Check if favorite
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT 1 FROM favorites WHERE word=?", (query,))
        is_fav = bool(c.fetchone())
        conn.close()

        # Fetch extra metrics
        syns, ants, exms = fetch_extra_data(query)

        return jsonify({
            "status": "success",
            "type": "exact",
            "word": query,
            "meanings": WORD_DATA[query][:5],
            "is_favorite": is_fav,
            "synonyms": syns,
            "antonyms": ants,
            "examples": exms,
            "conversational": query != raw_query.lower().strip(' ?.!').replace('"', '').replace("'", '')
        })
    else:
        suggestions = difflib.get_close_matches(query, list(WORD_DATA.keys()), n=4, cutoff=0.7)
        return jsonify({
            "status": "success",
            "type": "suggestion",
            "suggestions": suggestions,
            "parsed_word": query
        })

@app.route('/translate', methods=['POST'])
def translate():
    word = request.json.get('word', '').strip()
    try:
        translated = GoogleTranslator(source='en', target='ta').translate(word)
        return jsonify({"status": "success", "tamil": translated})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})

@app.route('/toggle_favorite', methods=['POST'])
def toggle_favorite():
    word = request.json.get('word', '').strip().lower()
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT 1 FROM favorites WHERE word=?", (word,))
    if c.fetchone():
        c.execute("DELETE FROM favorites WHERE word=?", (word,))
        status = "removed"
    else:
        c.execute("INSERT INTO favorites (word) VALUES (?)", (word,))
        status = "added"
    conn.commit()
    conn.close()
    return jsonify({"status": status})

@app.route('/favorites', methods=['GET'])
def get_favorites():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT word FROM favorites ORDER BY id DESC")
    favs = [row[0] for row in c.fetchall()]
    conn.close()
    return jsonify({"favorites": favs})

@app.route('/quiz', methods=['GET'])
def get_quiz():
    if not WORD_DATA:
        return jsonify({"status": "error"})
    
    words = list(WORD_DATA.keys())
    correct_word = random.choice(words)
    meaning = random.choice(WORD_DATA[correct_word])
    options = [correct_word]
    while len(options) < 4:
        wrong = random.choice(words)
        if wrong not in options: options.append(wrong)
    random.shuffle(options)
    
    return jsonify({
        "status": "success",
        "question": meaning,
        "options": options,
        "answer": correct_word
    })

@app.route('/suggestions', methods=['POST'])
def suggestions():
    prefix = request.json.get('prefix', '').lower().strip()
    if not prefix or len(prefix) < 1:
        return jsonify({"suggestions": []})
    
    # Fast prefix matching
    matches = [w for w in WORD_DATA.keys() if w.startswith(prefix)]
    # If not enough prefix matches, try 'contains'
    if len(matches) < 5:
        more = [w for w in WORD_DATA.keys() if prefix in w and w not in matches]
        matches.extend(more)
        
    return jsonify({"suggestions": matches[:6]})

@app.route('/history', methods=['GET'])
def get_history():
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT DISTINCT word FROM history ORDER BY id DESC LIMIT 50")
        hist = [row[0] for row in c.fetchall()]
        conn.close()
        return jsonify({"history": hist})
    except:
        return jsonify({"history": []})

def show_word_of_the_day():
    while True:
        try:
            if WORD_DATA:
                word = random.choice(list(WORD_DATA.keys()))
                meaning = WORD_DATA[word][0]
                notification.notify(
                    title=f"Word of the Day: {word.capitalize()}",
                    message=meaning,
                    app_name="Dictionary AI",
                    timeout=10
                )
            time.sleep(86400) # Every 24 hours
        except:
            time.sleep(60)

def register_hotkeys():
    # Show the app when Ctrl+Shift+D is pressed
    keyboard.add_hotkey('ctrl+shift+d', lambda: WINDOW.restore() if WINDOW else None)
    keyboard.add_hotkey('ctrl+shift+d', lambda: WINDOW.show() if WINDOW else None)

def create_image():
    # Simple icon for system tray
    img = Image.new('RGB', (64, 64), color = (99, 102, 241))
    d = ImageDraw.Draw(img)
    d.text((15, 20), "AI", fill=(255,255,255))
    return img

def show_window(icon, item):
    if WINDOW:
        WINDOW.show()

def exit_app(icon, item):
    icon.stop()
    os._exit(0)

def setup_tray():
    menu = pystray.Menu(
        pystray.MenuItem('Show Dictionary', show_window),
        pystray.MenuItem('Exit', exit_app)
    )
    icon = pystray.Icon("Dictionary AI", create_image(), "Dictionary AI", menu)
    icon.run()

def on_closing():
    # Hide window instead of destroying
    if WINDOW:
        WINDOW.hide()
    return False

def start_server():
    app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)

if __name__ == '__main__':
    # Start WOTD thread
    threading.Thread(target=show_word_of_the_day, daemon=True).start()
    
    # Start server
    threading.Thread(target=start_server, daemon=True).start()
    
    # Register system-wide shortcut
    try:
        register_hotkeys()
    except:
        print("Note: Hotkeys require admin privileges on some systems.")
    
    # Start system tray
    threading.Thread(target=setup_tray, daemon=True).start()
    
    print("🚀 Starting Desktop App... (Close window to minimize to tray)")
    WINDOW = webview.create_window('AI Dictionary Desktop', 'http://127.0.0.1:5000', width=800, height=850)
    WINDOW.events.closing += on_closing
    webview.start()
