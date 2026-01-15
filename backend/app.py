import os
import json
import faiss
import numpy as np
from flask import Flask, request, jsonify
from flask_cors import CORS

from langchain_core.messages import HumanMessage
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_google_genai import ChatGoogleGenerativeAI
from dotenv import load_dotenv


# -------------------------
# CONFIG
# -------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOCS_PATH = os.path.join(BASE_DIR, "embedding")
VECTORS_NPY = f"{DOCS_PATH}/vectors.npy"
TEXTS_JSON = f"{DOCS_PATH}/texts.json"
METADATA_JSON = f"{DOCS_PATH}/metadatas.json"
FAISS_INDEX_PATH = f"{DOCS_PATH}/faiss.index"

EMBED_MODEL = "intfloat/e5-mistral-7b-instruct"
TOP_K = 20

# IMPORTANT: do NOT hardcode API keys in code.
# Set in terminal:
#   export GOOGLE_API_KEY="YOUR_KEY"
# Windows PowerShell:
#   setx GOOGLE_API_KEY "YOUR_KEY"
#os.environ["GOOGLE_API_KEY"] = "AIzaSyCJonmcS_6RY4dZ5U_wCHF7dVamLlHUMzw"
#GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
#if not GOOGLE_API_KEY:
 #   print("WARNING: GOOGLE_API_KEY is not set. LLM calls will fail.")

 # -------------------------
# ENV SETUP (SAFE)
# -------------------------
load_dotenv()  # loads .env into environment

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
if not GOOGLE_API_KEY:
    raise RuntimeError("GOOGLE_API_KEY not found. Check your .env file.")




if not os.path.exists(DOCS_PATH):
    raise FileNotFoundError(f"Missing folder: {DOCS_PATH}")

vectors = np.load(VECTORS_NPY)  # optional, kept if you need it later

with open(TEXTS_JSON, "r", encoding="utf-8") as f:
    texts = json.load(f)
with open(METADATA_JSON, "r", encoding="utf-8") as f:
    metadatas = json.load(f)

index = faiss.read_index(FAISS_INDEX_PATH)
print("Loaded FAISS index:", index)

hf = HuggingFaceEmbeddings(
    model_name=EMBED_MODEL,
    encode_kwargs={"normalize_embeddings": True},
)

model = ChatGoogleGenerativeAI(model="gemini-2.5-flash-lite")

# -------------------------
# Retrieval + Answering
# -------------------------
def retrieve_topk(query: str, k: int = TOP_K):
    qvec = np.array(hf.embed_query(f"query: {query}"), dtype=float)

    if hasattr(index, "hnsw"):
        try:
            index.hnsw.efSearch = max(k * 2, 50)
        except Exception:
            pass

    D, I = index.search(qvec.reshape(1, -1), k)

    results = []
    for score, idx in zip(D[0], I[0]):
        if int(idx) < 0:
            continue
        results.append(
            {
                "score": float(score),
                "text": texts[int(idx)],
                "metadata": metadatas[int(idx)],
            }
        )
    return results


def get_answer(query: str, k: int = TOP_K, llm=model, max_context_chars: int = 12000) -> dict:
    results = retrieve_topk(query, k=k)

    context_parts = []
    total = 0
    for i, r in enumerate(results, start=1):
        meta = r.get("metadata", {})
        meta_str = (
            ", ".join([f"{kk}={vv}" for kk, vv in meta.items()])
            if isinstance(meta, dict)
            else str(meta)
        )
        chunk = (
            f"[Source {i} | score={r['score']:.4f}"
            + (f" | {meta_str}" if meta_str else "")
            + "]\n"
            f"{r['text']}\n"
        )
        if total + len(chunk) > max_context_chars:
            break
        context_parts.append(chunk)
        total += len(chunk)

    context = "\n---\n".join(context_parts).strip()

    prompt = f"""
        You are a helpful assistant.

        Task:
        Answer the user's question using ONLY the Sources below.

        Rules:
        - Write a clear, human-readable answer (not a dump of retrieved text).
        - Do NOT copy long passages from Sources. Paraphrase.
        - If exact wording is necessary, quote at most 1–2 short sentences.
        - Add citations like [Source 2] at the end of sentences that use that info.
        - If the Sources do not contain the answer, say: "I don't know based on the provided sources."

        User question:
        {query}

        Sources:
        {context}
        """.strip()


    resp = llm.invoke([HumanMessage(content=prompt)])
    answer_text = getattr(resp, "content", str(resp))

    return {"answer": answer_text, "sources": results}


# -------------------------
# Flask App
# -------------------------
app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

# Root route so browser "opens" something (prevents 404 on /)
@app.get("/")
def home():
    return jsonify(
        {
            "service": "RAG backend",
            "endpoints": {
                "POST /chat": {
                    "body": {"message": "your question", "k": TOP_K},
                    "returns": {"answer": "string", "sources": "list"},
                }
            },
        }
    )

@app.post("/chat")
def chat():
    data = request.get_json(silent=True) or {}
    query = (data.get("message") or "").strip()
    k = int(data.get("k") or TOP_K)

    if not query:
        return jsonify({"error": "message is required"}), 400

    try:
        out = get_answer(query, k=k)
        return jsonify({"answer": out["answer"], "sources": out["sources"]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500



if __name__ == "__main__":
    print("\n🚀 Starting Flask server...")
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)
