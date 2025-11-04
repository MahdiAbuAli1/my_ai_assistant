# project_core/processing/3_run_ingestion.py

import os
import logging
import json
import uuid
from datetime import datetime
from tqdm import tqdm

# --- استيراد المكتبات الضرورية ---
from langchain.docstore.document import Document
from langchain.storage import LocalFileStore
from langchain.vectorstores.chroma import Chroma

# --- استيراد الوحدات المخصصة ---
from project_core.core.config import (
    BASE_DIR,
    get_embeddings_model,
    VECTORSTORE_PATH,
    DOCSTORE_PATH,
    COLLECTION_NAME
)

# --- إعداد نظام التسجيل ---
LOGS_DIR = os.path.join(BASE_DIR, "logs")
if not os.path.exists(LOGS_DIR): os.makedirs(LOGS_DIR)
log_filename = datetime.now().strftime(f"ingestion_run_%Y-%m-%d_%H-%M-%S.log")
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(name)s - %(message)s', handlers=[logging.FileHandler(os.path.join(LOGS_DIR, log_filename), encoding='utf-8'), logging.StreamHandler()])
logger = logging.getLogger("ingestion_pipeline")

# --- تعريف المجلدات وملف السجل ---
ENRICHED_DIR = os.path.join(BASE_DIR, "enriched_outputs")
PROCESSED_LOG_FILE = os.path.join(ENRICHED_DIR, "processed_log.json")

def load_processed_files_log():
    """تحميل سجل الملفات التي تم تخزينها سابقًا."""
    if os.path.exists(PROCESSED_LOG_FILE):
        with open(PROCESSED_LOG_FILE, 'r', encoding='utf-8') as f:
            return set(json.load(f))
    return set()

def save_processed_files_log(processed_files):
    """حفظ السجل المحدث للملفات المخزنة."""
    with open(PROCESSED_LOG_FILE, 'w', encoding='utf-8') as f:
        json.dump(list(processed_files), f)

def run_ingestion():
    logger.info("="*50 + "\n🚀 بدء المرحلة الثالثة: التخزين الذكي...\n" + "="*50)

    # --- تهيئة قواعد البيانات ---
    try:
        embedding_model = get_embeddings_model()
        
        # مخزن المستندات لحفظ البيانات الكاملة
        doc_store = LocalFileStore(DOCSTORE_PATH)
        
        # قاعدة البيانات المتجهة للبحث الدلالي
        vectorstore = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embedding_model,
            persist_directory=VECTORSTORE_PATH,
        )
        logger.info("✅ تم تهيئة قواعد البيانات بنجاح.")
    except Exception as e:
        logger.error(f"❌ فشل كارثي في تهيئة قواعد البيانات: {e}")
        return

    # --- تحديد الملفات الجديدة التي تحتاج إلى تخزين ---
    processed_files_log = load_processed_files_log()
    all_files = [f for f in os.listdir(ENRICHED_DIR) if f.endswith(".json") and f != "processed_log.json"]
    files_to_ingest = [f for f in all_files if f not in processed_files_log]

    if not files_to_ingest:
        logger.warning("لا توجد ملفات جديدة لتخزينها. كل شيء محدّث.")
        return

    logger.info(f"🔍 تم العثور على {len(files_to_ingest)} ملفات جديدة تحتاج إلى تخزين.")

    all_docs_for_vectorstore = []
    all_contents_for_docstore = []
    all_doc_ids = []

    # --- تجميع البيانات من الملفات الجديدة ---
    for filename in tqdm(files_to_ingest, desc="قراءة الملفات المثرية"):
        file_path = os.path.join(ENRICHED_DIR, filename)
        with open(file_path, 'r', encoding='utf-8') as f:
            chunks = json.load(f)

        for chunk in chunks:
            doc_id = str(uuid.uuid4())
            
            # إعداد المستند لقاعدة البيانات المتجهة (يحتوي على المحتوى المُثرى فقط)
            doc_for_vectorstore = Document(
                page_content=chunk.get("enriched_content", ""),
                metadata={
                    "doc_id": doc_id, # رابط لمخزن المستندات
                    **chunk.get("metadata", {})
                }
            )
            all_docs_for_vectorstore.append(doc_for_vectorstore)
            
            # إعداد المحتوى الكامل لمخزن المستندات
            # نحتاج إلى تحويل القاموس إلى بايتات لتخزينه
            content_bytes = json.dumps(chunk, ensure_ascii=False).encode('utf-8')
            all_contents_for_docstore.append((doc_id, content_bytes))
            
    if not all_docs_for_vectorstore:
        logger.warning("لم يتم العثور على أي محتوى جديد لتخزينه.")
        return

    # --- التخزين الفعلي بالدفعات ---
    try:
        logger.info(f"💾 بدء تخزين {len(all_docs_for_vectorstore)} قطعة معلومات...")
        
        # 1. التخزين في قاعدة البيانات المتجهة (يتم بالدفعات تلقائيًا)
        vectorstore.add_documents(documents=all_docs_for_vectorstore)
        logger.info(f"✅ تم بنجاح إضافة المتجهات إلى ChromaDB في: {VECTORSTORE_PATH}")

        # 2. التخزين في مخزن المستندات
        doc_store.mset(all_contents_for_docstore)
        logger.info(f"✅ تم بنجاح حفظ المحتوى الأصلي في مخزن المستندات في: {DOCSTORE_PATH}")

        # 3. تحديث سجل الملفات المعالجة
        processed_files_log.update(files_to_ingest)
        save_processed_files_log(processed_files_log)
        
        logger.info("\n🎉 اكتملت مرحلة التخزين بنجاح! أصبح النظام جاهزًا للاستعلام.")

    except Exception as e:
        logger.error(f"❌ حدث خطأ فادح أثناء عملية التخزين: {e}")

if __name__ == "__main__":
    run_ingestion()
