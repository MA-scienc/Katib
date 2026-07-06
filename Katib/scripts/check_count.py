import os
from qdrant_client import QdrantClient

env_file = r'C:\Users\ahtes\Projects\Katib\LocalDev\local-dev.env'
secret_file = r'C:\Users\ahtes\Projects\Katib\LocalDev\secrets\qdrant_api_key'

url = ""
key = ""

with open(env_file, 'r') as f:
    for line in f:
        if 'QDRANT_ENDPOINT_URL' in line:
            url = line.split('=',1)[1].strip(' "\'\n')

with open(secret_file, 'r') as f:
    key = f.read().strip()

client = QdrantClient(url=url, api_key=key)
print("TOTAL POINTS:", client.count(collection_name='quran_hybrid').count)
