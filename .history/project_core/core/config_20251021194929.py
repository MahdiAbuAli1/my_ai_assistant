# project_core/core/config.py

import os
from langchain_community.chat_models import ChatOllama
from langchain_community.embeddings import OllamaEmbeddings

# --- المسارات الأساسية للمشروع ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA_SOURCES_DIR = os.path.join(BASE_DIR, "data_sources")
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
LOGS_DIR = os.path.join(BASE_DIR, "logs")

# --- إعدادات مخازن البيانات ---
VECTORSTORE_PATH = os.path.join(STORAGE_DIR, "arabic_multimodal_vector_db")
DOCSTORE_PATH = os.path.join(STORAGE_DIR, "arabic_doc_store")
COLLECTION_NAME = "arabic_multimodal_collection"

# --- إعدادات إضافية ---
ENABLE_PROCESSING_ENRICHMENT = True

# --- إعداد نماذج اللغة المحلية العربية عبر Ollama ---

def get_multimodal_llm():
    """ يوفر نموذجًا متعدد الوسائط لفهم ووصف الصور. """
    return ChatOllama(model="qwen2.5vl:7b")

# --- هذه هي الدالة المفقودة ---
def get_text_enrichment_llm():
    """
    يوفر نموذجًا لغويًا لإثراء وتنظيم النصوص قبل التضمين.
    (استخدام النموذج الموجود لديك بالفعل لهذه المهمة)
    """
    return ChatOllama(model="qwen2:7b-instruct-q3_K_M")

def get_text_generation_llm():
    """
    يوفر النموذج اللغوي الكبير لتوليد الإجابة النهائية للمستخدم.
    (سيتم تنزيله لاحقًا عند بناء الـ API)
    """
    return ChatOllama(model="qwen3:8b")

def get_embeddings_model():
    """ يوفر نموذج التضمين لتحويل النصوص إلى متجهات. """
    return OllamaEmbeddings(model="qwen3-embedding:4b")
