import pandas as pd
import difflib
import time
import os

# Function to load the dictionary
def load_data(file_path):
    print("🤖 AI: Loading vocabulary database... please wait.")
    start_time = time.time()
    try:
        # Check if the file exists
        if not os.path.exists(file_path):
            print(f"❌ Error: {file_path} not found.")
            return {}

        # Reading the CSV using pandas for speed
        # Specifying low_memory=False to avoid DtypeWarning
        df = pd.read_csv(file_path, low_memory=False)
        
        # Ensure all words are strings and lowercase for uniform searching
        df['word'] = df['word'].astype(str).str.lower()
        
        # Creating a dictionary where each word maps to its wordtype and definition
        # Using a dictionary for O(1) average lookup time
        data = {}
        for index, row in df.iterrows():
            word = row['word']
            # If word is already in dict, we can append new meanings or keep the first one
            # The dictionary usually has multiple meanings for some words.
            definition = f"({row['wordtype']}) {row['definition']}" if pd.notna(row['wordtype']) else row['definition']
            
            if word not in data:
                data[word] = [definition]
            else:
                data[word].append(definition)
        
        end_time = time.time()
        print(f"✅ AI: Loaded {len(data)} words in {end_time - start_time:.2f} seconds.")
        return data
    except Exception as e:
        print(f"❌ Error loading CSV: {e}")
        return {}

def chatbot():
    data = load_data("vocabulary.csv")
    
    if not data:
        print("🤖 AI: Sorry, I couldn't load the vocabulary. Please check your CSV file.")
        return

    print("\n" + "="*50)
    print("   🌐 OFFLINE DICTIONARY CHATBOT IS READY! 🌐   ")
    print("="*50)
    print("🤖 AI: Hello! I'm your offline vocabulary assistant.")
    print("🤖 AI: Ask me any word, or type 'exit' or 'quit' to stop.")

    while True:
        user_input = input("\n👤 YOU : ").strip().lower()

        if user_input in ['exit', 'quit']:
            print("🤖 AI: Goodbye! Have a great day!")
            break

        if not user_input:
            continue

        # Exact match
        if user_input in data:
            meanings = data[user_input]
            print(f"🤖 AI: Found {len(meanings)} meaning(s) for '{user_input}':")
            for i, m in enumerate(meanings, 1):
                print(f"   {i}. {m}")
        else:
            # Fuzzy match (suggestions) if no exact match found
            # Get close matches using difflib
            suggestions = difflib.get_close_matches(user_input, data.keys(), n=3, cutoff=0.7)
            
            if suggestions:
                print(f"🤖 AI: Sorry, I couldn't find '{user_input}'. Did you mean:")
                for s in suggestions:
                    print(f"      👉 {s}")
            else:
                print(f"🤖 AI: I'm sorry, I couldn't find '{user_input}' in my database.")

if __name__ == "__main__":
    chatbot()