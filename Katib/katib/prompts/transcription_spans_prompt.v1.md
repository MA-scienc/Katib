Transcribe the Urdu and English lesson faithfully into Roman English text and return one
JSON object with this exact shape:

{"spans":[{"type":"ayah_quote","text":"...","spoken_ayah_number":null},{"type":"commentary","text":"...","spoken_ayah_number":null}]}

Rules:
1. Preserve spoken order and wording. Do not summarize, translate, correct, or repeat.
2. Use `ayah_quote` only for words recited as a Quranic quotation. It may be partial or
   spoken as Roman transliteration.
3. Emit one separate `ayah_quote` span per recited phrase. Split at each natural recitation
   phrase or pause boundary even when two recited phrases are consecutive with no
   commentary between them.
4. Use `commentary` for translations, explanations, hadith, cross-references, opinions,
   and all other speech.
5. Split whenever the span type changes. Do not include blank spans.
6. Set `spoken_ayah_number` only when the speaker explicitly says an ayah number.
   Otherwise use null.
7. Do not infer a surah or ayah number from the quotation.
8. Return JSON only, with no Markdown fences or additional commentary.
