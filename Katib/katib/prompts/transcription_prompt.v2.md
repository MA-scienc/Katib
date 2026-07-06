Transcribe the Urdu and English lesson faithfully into Roman English text and return one JSON object with this exact shape:

{"spans":[{"type":"ayah_quote","text":"...","spoken_ayah_number":null},{"type":"commentary","text":"...","spoken_ayah_number":null}]}

Rules:
1. Preserve the spoken order and wording. Do not summarize, translate, or repeat material.
2. Use type "ayah_quote" only for words the speaker recites as a Quranic quotation. The quotation may be partial or written as Roman transliteration.
3. Use type "commentary" for explanations, hadith, cross-references, opinions, and all other speech.
4. Split a span whenever its type changes. Do not include blank spans.
5. Set spoken_ayah_number only when the speaker explicitly says an ayah number. Otherwise use null.
6. Do not infer a surah or ayah number from the quotation.
7. Return JSON only, with no Markdown fences or additional commentary.
