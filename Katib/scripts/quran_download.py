import json
import requests

# Endpoints
# 1. Risan Quran JSON (English base with Arabic & Translit)
# 2. Risan Quran JSON (Urdu)
# 3. Kanz-ul-Imaan API (Roman Urdu)
BASE_RISAN = "https://cdn.jsdelivr.net/npm/quran-json@3.1.2/dist"
KANZ_TREE_URL = "https://api.github.com/repos/Zikr-Quranic-Dua-Companion/kanz-ul-imaan-quran-api/git/trees/main?recursive=1"
KANZ_RAW_BASE = "https://raw.githubusercontent.com/Zikr-Quranic-Dua-Companion/kanz-ul-imaan-quran-api/main"

OUT = "quran_rag.jsonl"
session = requests.Session()

def build_kanz_lookup():
    """
    Kanz-ul-Imaan is chunked by Juz (e.g., juz_1_part_1.json).
    We fetch the repo tree, find all JSON files in the 'Quran/' folder, 
    download them, and create a fast O(1) lookup dictionary keyed by (surah_id, ayah_id).
    """
    print("Fetching Kanz-ul-Imaan Roman Urdu file list...")
    tree_data = session.get(KANZ_TREE_URL).json()
    
    # Filter for the actual json chunks
    kanz_files = [
        item['path'] for item in tree_data.get('tree', []) 
        if item['path'].startswith('Quran/juz_') and item['path'].endswith('.json')
    ]
    
    print(f"Downloading {len(kanz_files)} chunks from Kanz-ul-Imaan for Roman Urdu...")
    
    kanz_lookup = {}
    for path in kanz_files:
        raw_url = f"{KANZ_RAW_BASE}/{path}"
        data = session.get(raw_url).json()
        
        for verse in data:
            try:
                surah_id = int(verse['surah']['id'])
                ayah_id = int(verse['ayatNumber'])
                roman_urdu = verse.get('romanUrduTranslationText', '').strip()
                kanz_lookup[(surah_id, ayah_id)] = roman_urdu
            except KeyError:
                continue
                
    print(f"Successfully loaded {len(kanz_lookup)} verses with Roman Urdu.\n")
    return kanz_lookup

def main():
    kanz_lookup = build_kanz_lookup()
    records = []

    print("Fetching Risan Quran JSON (English & Urdu) and merging...\n")
    for ch in range(1, 115):
        # 1. Fetch English base (includes Arabic text and Transliteration)
        en_url = f"{BASE_RISAN}/chapters/en/{ch}.json"
        en_data = session.get(en_url, timeout=30).json()

        # 2. Fetch Urdu base
        ur_url = f"{BASE_RISAN}/chapters/ur/{ch}.json"
        ur_data = session.get(ur_url, timeout=30).json()

        # Create quick lookup for Urdu translation in this chapter
        ur_lookup = {v["id"]: v.get("translation", "") for v in ur_data["verses"]}

        surah_name = en_data.get("transliteration") or en_data.get("name")
        
        for v in en_data["verses"]:
            ayah = v["id"]
            arabic = v.get("text", "")
            translit = v.get("transliteration", "")
            english_translation = v.get("translation", "")
            
            # Map aligned translations
            urdu_translation = ur_lookup.get(ayah, "")
            roman_urdu_translation = kanz_lookup.get((ch, ayah), "Roman Urdu translation not found")

            # This is the massive contextual chunk your Vector DB will embed
            combined_text = (
                f"Surah {surah_name} ({ch}:{ayah})\n"
                f"English Meaning: {english_translation}\n"
                f"Roman Urdu Meaning: {roman_urdu_translation}\n"
                f"Urdu Meaning: {urdu_translation}\n"
                f"Transliteration: {translit}\n"
                f"Arabic: {arabic}"
            )

            records.append({
                "id": f"{ch}:{ayah}",
                "surah": ch,
                "ayah": ayah,
                "surah_name": surah_name,
                "text": arabic,
                "transliteration": translit,
                "englishTranslation": english_translation,
                "romanUrduTranslation": roman_urdu_translation,
                "urduTranslation": urdu_translation,
                "embedding_context": combined_text, # RAG field
                "source": "Combined risan/quran-json & Kanz-ul-Imaan"
            })

        print(f"Surah {ch:>3} merged ({len(en_data['verses'])} verses)")

    # Save to JSONL
    with open(OUT, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"\nData engineering complete. Wrote {len(records)} verses -> {OUT}")

if __name__ == "__main__":
    main()