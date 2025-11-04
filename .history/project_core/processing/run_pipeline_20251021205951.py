# project_core/processing/run_pipeline.py

import os
import logging
import json
from datetime import datetime

# --- استيراد المكتبات الأساسية ---
# تجاهل تحذيرات الإهمال لجعل المخرجات أنظف في هذه المرحلة
import warnings
from langchain_core._api.deprecation import LangChainDeprecationWarning
warnings.filterwarnings("ignore", category=LangChainDeprecationWarning)


from langchain_community.vectorstores import Chroma
from langchain.storage import LocalFileStore
from langchain.embeddings import CacheBackedEmbeddings
from langchain.retrievers.multi_vector import MultiVectorRetriever

# --- استيراد الوحدات المخصصة من المشروع ---
from project_core.core.config import (
    DATA_SOURCES_DIR,
    VECTORSTORE_PATH,
    DOCSTORE_PATH,
    LOGS_DIR,
    BASE_DIR,
    get_embeddings_model,
)
from project_core.processing.pipeline import process_document_elements

# ==============================================================================
# 0. إعداد نظام التسجيل (Logging)
# ==============================================================================
def setup_logging():
    """
    إعداد نظام التسجيل لحفظ المخرجات في ملف وعرضها على الشاشة.
    """
    # التأكد من وجود مجلد السجلات
    if not os.path.exists(LOGS_DIR):
        os.makedirs(LOGS_DIR)
    
    log_filename = datetime.now().strftime(f"pipeline_run_%Y-%m-%d_%H-%M-%S.log")
    log_filepath = os.path.join(LOGS_DIR, log_filename)

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(name)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filepath, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    # تحديد اسم للمسجل لتتبعه بسهولة
    logger = logging.getLogger("run_pipeline")
    logger.info(f"سيتم حفظ سجلات هذه العملية في الملف: {log_filepath}")
    return logger

logger = setup_logging()

# ==============================================================================
# 1. الدالة الرئيسية لتشغيل خط الأنابيب
# ==============================================================================
def main():
    """
    الدالة الرئيسية التي تمر على كل الملفات، تعالجها، وتبني المخازن.
    """
    all_documents_for_embedding = []
    all_doc_ids = []
    all_original_contents = []

    # --- إنشاء مجلد لمخرجات التصحيح والمراجعة ---
    DEBUG_DIR = os.path.join(BASE_DIR, "debug_outputs")
    if not os.path.exists(DEBUG_DIR):
        os.makedirs(DEBUG_DIR)
    logger.info(f"سيتم حفظ نتائج المراجعة (debug outputs) في المجلد: {DEBUG_DIR}")

    # --- الخطوة 1: مسح ومعالجة كل الملفات لكل نظام ---
    logger.info("="*50)
    logger.info("🚀 بدء المرحلة الأولى: مسح ومعالجة الملفات المصدر...")
    logger.info("="*50)

    if not os.path.exists(DATA_SOURCES_DIR):
        logger.error(f"مجلد المصادر '{DATA_SOURCES_DIR}' غير موجود. لا يمكن المتابعة.")
        return

    for tenant_id in os.listdir(DATA_SOURCES_DIR):
        tenant_path = os.path.join(DATA_SOURCES_DIR, tenant_id)
        if os.path.isdir(tenant_path):
            logger.info(f"\n--- المسح داخل مجلد النظام: [{tenant_id}] ---")
            for file_name in os.listdir(tenant_path):
                file_path = os.path.join(tenant_path, file_name)
                
                # معالجة الملف واستلام العناصر المجهزة
                docs, ids, contents = process_document_elements(file_path, tenant_id)
                
                # --- حفظ مخرجات التصحيح لمراجعة الجودة ---
                if docs:
                    debug_data = {
                        "source_file": file_name,
                        "tenant_id": tenant_id,
                        "processed_elements": []
                    }
                    for i, doc in enumerate(docs):
                        # تحديد نوع المحتوى الأصلي للمراجعة
                        original_content_type = "text"
                        if isinstance(contents[i], bytes):
                             original_content_type = "image_bytes" # في حال كانت صورًا ثنائية
                        elif contents[i].strip().startswith('<table'):
                             original_content_type = "html_table"

                        debug_data["processed_elements"].append({
                            "doc_id": ids[i],
                            "enriched_content_for_embedding": doc.page_content,
                            "original_content_type": original_content_type,
                        })
                    
                    debug_filename = f"{tenant_id}_{os.path.splitext(file_name)[0]}.json"
                    with open(os.path.join(DEBUG_DIR, debug_filename), 'w', encoding='utf-8') as f:
                        json.dump(debug_data, f, ensure_ascii=False, indent=4)
                # --- نهاية جزء التصحيح ---

                all_documents_for_embedding.extend(docs)
                all_doc_ids.extend(ids)
                all_original_contents.extend(contents)

    if not all_documents_for_embedding:
        logger.warning("لم يتم العثور على أي محتوى قابل للمعالجة في جميع الملفات. انتهى.")
        return

    # --- الخطوة 2: إعداد المخازن (Vectorstore و Docstore) ---
    logger.info("="*50)
    logger.info("🚀 بدء المرحلة الثانية: إعداد قواعد البيانات للتخزين...")
    logger.info("="*50)
    
    vectorstore = Chroma(
        collection_name="rag-chroma",
        embedding_function=get_embeddings_model(),
        persist_directory=VECTORSTORE_PATH
    )
    
    doc_store = LocalFileStore(DOCSTORE_PATH)

    # --- الخطوة 3: تخزين البيانات في المخازن ---
    if all_documents_for_embedding:
        # --- الحل الحاسم لخطأ التخزين ---
        # تحويل كل المحتويات النصية إلى bytes قبل تخزينها، مع الحفاظ على الصور كما هي
        encoded_original_contents = []
        for content in all_original_contents:
            if isinstance(content, str):
                encoded_original_contents.append(content.encode('utf-8'))
            else: # يفترض أن يكون bytes (صور)
                encoded_original_contents.append(content)
        
        logger.info(f"بدء تخزين {len(all_documents_for_embedding)} عنصر في قواعد البيانات...")
        vectorstore.add_documents(all_documents_for_embedding)
        doc_store.mset(list(zip(all_doc_ids, encoded_original_contents)))
        
        logger.info("\n🎉 اكتمل بناء خط أنابيب معالجة البيانات بنجاح!")
        logger.info(f"  - تم حفظ قاعدة المتجهات في: '{VECTORSTORE_PATH}'")
        logger.info(f"  - تم حفظ العناصر الأصلية في: '{DOCSTORE_PATH}'")
        logger.info(f"  - تم حفظ ملفات المراجعة في: '{DEBUG_DIR}'")
    else:
        logger.warning("لم يتم العثور على عناصر للتخزين.")

# --- نقطة انطلاق البرنامج ---
if __name__ == "__main__":
    main()
