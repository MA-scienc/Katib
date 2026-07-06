from qdrant_client import QdrantClient
from common.config import read_secret_file
from katib.config import settings

print("Endpoint URL:", settings.qdrant_endpoint_url)
print("API Key:", "Found" if read_secret_file(settings.qdrant_api_key_name) else "Missing")

qdrant = QdrantClient(url=settings.qdrant_endpoint_url, api_key=read_secret_file(settings.qdrant_api_key_name))
try:
    qdrant = QdrantClient(url=settings.qdrant_endpoint_url, api_key=read_secret_file(settings.qdrant_api_key_name))
    print("Default config collections:", qdrant.get_collections())
except Exception as e:
    print("Default config failed:", repr(e))

try:
    url = settings.qdrant_endpoint_url + ":6333"
    qdrant = QdrantClient(url=url, api_key=read_secret_file(settings.qdrant_api_key_name))
    print("Port 6333 config collections:", qdrant.get_collections())
except Exception as e:
    print("Port 6333 failed:", repr(e))
