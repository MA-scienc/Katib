import json

with open(r'C:\Users\ahtes\.gemini\antigravity-ide\brain\6ef1d739-d499-4fd3-be56-952bfac62856\.system_generated\steps\11\content.md', 'r', encoding='utf-8') as f:
    content = f.read()
    
start_idx = content.find('{')
end_idx = content.rfind('}') + 1

if start_idx != -1 and end_idx != 0:
    data = json.loads(content[start_idx:end_idx])
    
    found = False
    for k, v in data.items():
        lang = v.get('language', '').lower()
        name = v.get('name', '').lower()
        if 'urdu' in lang or 'hindi' in lang:
            if 'la' in k.lower() or 'roman' in name or 'latin' in name or v.get('direction', '').lower() == 'ltr':
                print(f"{k}: {v['name']} ({v['language']}) - Direction: {v.get('direction', '')}")
                found = True
    
    if not found:
        print("No Roman Urdu/Hindi translations found that match the criteria.")
else:
    print("Could not find JSON in the content file.")
