import os
import sys
from dotenv import load_dotenv

load_dotenv()


def _setting(name, default=""):
    """Read local environment values or Streamlit Community Cloud secrets."""
    value = os.getenv(name)
    if value not in (None, ""):
        return value
    # Streamlit loads secrets into its own mapping, not os.environ. Avoid
    # importing Streamlit in API/CLI processes unless the UI already loaded it.
    streamlit = sys.modules.get("streamlit")
    if streamlit is not None:
        try:
            return streamlit.secrets.get(name, default)
        except Exception:
            pass
    return default

# ---------- paths ----------
DATA_DIR = _setting("DATA_DIR", "data")
PDF_DIR = f"{DATA_DIR}/pdfs"
CHUNKS_FILE = f"{DATA_DIR}/chunks.jsonl"
TRIPLES_FILE = f"{DATA_DIR}/triples.jsonl"
DONE_FILE = f"{DATA_DIR}/extract_done.txt"
GRAPH_FILE = f"{DATA_DIR}/graph.json"
QDRANT_PATH = f"{DATA_DIR}/qdrant"
VECTOR_DIR = f"{DATA_DIR}/vectors"

# ---------- LLM (Groq) ----------
GROQ_API_KEY = _setting("GROQ_API_KEY")
GROQ_MODEL = _setting("GROQ_MODEL", "openai/gpt-oss-120b")
APP_PASSCODE = _setting("APP_PASSCODE")

# Upload limits: keep API and Streamlit ingestion bounded.
UPLOAD_MAX_FILES = int(_setting("UPLOAD_MAX_FILES", "20"))
UPLOAD_MAX_FILE_BYTES = int(_setting("UPLOAD_MAX_FILE_MB", "50")) * 1024 * 1024
UPLOAD_MAX_BATCH_BYTES = int(_setting("UPLOAD_MAX_BATCH_MB", "100")) * 1024 * 1024

# ---------- vector store: pgvector (Supabase) | qdrant (local folder) | numpy ----------
VECTOR_BACKEND = _setting("VECTOR_BACKEND", "qdrant")
SUPABASE_DB_URL = _setting("SUPABASE_DB_URL")      # Supabase "Session pooler" connection string
PG_TABLE = _setting("PG_TABLE", "icmr_chunks")
COLLECTION = _setting("QDRANT_COLLECTION", "icmr_stw")
EMBED_MODEL = _setting("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
EMBED_DIM = 384

# ---------- graph store: local (graph.json) | neo4j (optional) ----------
GRAPH_BACKEND = _setting("GRAPH_BACKEND", "local")
NEO4J_URI = _setting("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = _setting("NEO4J_USER", "neo4j")
NEO4J_PASS = _setting("NEO4J_PASS")
NEO4J_DATABASE = _setting("NEO4J_DATABASE", "neo4j")

# ---------- knowledge-graph schema ----------
NODE_LABELS = {
    "Condition", "Symptom", "Investigation", "Drug", "Procedure",
    "Complication", "RiskFactor", "CareLevel", "Specialty", "Chunk",
}
REL_TYPES = {
    "PRESENTS_WITH", "DIAGNOSED_BY", "TREATED_WITH", "MANAGED_BY",
    "HAS_COMPLICATION", "HAS_RISK_FACTOR", "REFER_TO", "CONTRAINDICATED_IN",
}
VALID_RELATION_PAIRS = {
    ("Condition", "PRESENTS_WITH", "Symptom"),
    ("Condition", "DIAGNOSED_BY", "Investigation"),
    ("Condition", "TREATED_WITH", "Drug"),
    ("Condition", "MANAGED_BY", "Procedure"),
    ("Condition", "HAS_COMPLICATION", "Complication"),
    ("Condition", "HAS_RISK_FACTOR", "RiskFactor"),
    ("Condition", "REFER_TO", "CareLevel"),
    ("Drug", "CONTRAINDICATED_IN", "Condition"),
    ("Procedure", "CONTRAINDICATED_IN", "Condition"),
}

# ---------- optional Redis cache for repeated retrieval queries ----------
REDIS_URL = _setting("REDIS_URL")
RETRIEVAL_CACHE_TTL = int(_setting("RETRIEVAL_CACHE_TTL", "300"))
RETRIEVAL_CACHE_VERSION = _setting("RETRIEVAL_CACHE_VERSION", "v1")
