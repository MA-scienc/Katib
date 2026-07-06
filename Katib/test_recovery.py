import json

def _recover_truncated_spans(text: str) -> list[dict]:
    last_brace = text.rfind('}')
    if last_brace == -1:
        return []
    
    truncated = text[:last_brace + 1]
    
    try:
        parsed = json.loads(truncated + "]}")
        return parsed.get("spans", [])
    except json.JSONDecodeError:
        pass
    
    cleaned = truncated
    while len(cleaned) > 15:
        try:
            parsed = json.loads(cleaned + "]}")
            return parsed.get("spans", [])
        except json.JSONDecodeError:
            idx = cleaned.rfind('}')
            if idx == -1:
                break
            cleaned = cleaned[:idx]
    return []

sample = '{"spans": [{"type": "ayah_quote", "text": "foo", "spoken_ayah_number": 1}, {"type": "commentary", "text": "gaadiyon ko, unki unko'

res = _recover_truncated_spans(sample)
print(res)
