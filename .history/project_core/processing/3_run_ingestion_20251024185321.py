# project_core/processing/3_run_ingestion.py

import os
import logging
import json
from datetime import datetime
from tqdm import tqdm

# --- استيراد المكتبات الضرورية ---
from langchain_community.vectorstores.chroma import Chroma
from langchain.storage import LocalFileStore
from langchain.text_splitter import RecursiveCharacterTextSplitter # <-- الإضافة الجديدة
from langchain.schema.document import Document

# --- استيراد الوحدات المخصصة ---
from project_core.core.config import (
    get_embeddings_model,
    ENRICHED_DIR,
    VECTORSTORE_PATH,
    DOCSTORE_PATH,
    COLLECTION_NAME,
    BASE_DIR
)
from project_core.processing.utils import load_processed_files_log, save_processed_files_log

# --- إعداد نظام التسجيل ---
LOGS_DIR = os.path.join(BASE_DIR, "logs")
if not os.path.exists(LOGS_DIR): os.makedirs(LOGS_DIR)
log_filename = datetime.now().strftime(f"ingestion_run_%Y-%m-%d_%H-%M-%S.log")
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(name)s - %(message)s', handlers=[logging.FileHandler(os.path.join(LOGS_DIR, log_filename), encoding='utf-8'), logging.StreamHandler()])
logger = logging.getLogger("ingestion_pipeline")

def run_ingestion():
    """
    الدالة الرئيسية لتشغيل مرحلة التخزين النهائي للبيانات.
    """
    logger.info("="*50 + "\n🚀 بدء المرحلة الثالثة: التخزين الذكي...\n" + "="*50)

    try:
        # --- تهيئة نموذج التضمين ---
        embeddings_model = get_embeddings_model()

        # --- تهيئة مخزن المستندات (لتخزين المحتوى الأصلي) ---
        if not os.path.exists(DOCSTORE_PATH): os.makedirs(DOCSTORE_PATH)
        fs = LocalFileStore(DOCSTORE_PATH)
        
        # --- تهيئة قاعدة البيانات المتجهة (Vector Store) ---
        vectorstore = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embeddings_model,
            persist_directory=VECTORSTORE_PATH,
        )
        logger.info("✅ تم تهيئة قواعد البيانات بنجاح.")

        # --- تهيئة قاطع النصوص الذكي (الإضافة الجديدة) ---
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,  # حجم كل قطعة (بالأحرف)
            chunk_overlap=200, # تداخل بين القطع للحفاظ على السياق
            length_function=len,
            is_separator_regex=False,
        )
        logger.info("✅ تم تهيئة قاطع النصوص الذكي.")

        # --- تحميل سجل الملفات التي تمت معالجتها ---
        processed_log = load_processed_files_log()
        
        # --- تحديد الملفات الجديدة التي تحتاج إلى تخزين ---
        all_files = [f for f in os.listdir(ENRICHED_DIR) if f.endswith(".json")]
        files_to_process = [f for f in all_files if f not in processed_log]

        if not files_to_process:
            logger.warning("🎉 لا توجد ملفات جديدة للتخزين. كل شيء محدّث!")
            return

        logger.info(f"🔍 تم العثور على {len(files_to_process)} ملفات جديدة تحتاج إلى تخزين.")

        all_docs_for_embedding = []
        all_original_contents = []
        all_doc_ids = []

        # --- قراءة ومعالجة الملفات الجديدة ---
        for filename in tqdm(files_to_process, desc="قراءة الملفات المثرية"):
            file_path = os.path.join(ENRICHED_DIR, filename)
            with open(file_path, 'r', encoding='utf-8') as f:
                chunks = json.load(f)
            
            for chunk in chunks:
                doc_id = f"{chunk['metadata']['tenant_id']}-{chunk['metadata']['source_file']}-{len(all_doc_ids)}"
                
                # --- التعامل مع المحتوى الأصلي ---
                original_content = chunk["original_content"]
                if chunk["type"] == "image":
                    # الصور لا تحتاج إلى ترميز، هي بالفعل نص (base64)
                    all_original_contents.append(original_content)
                else:
                    # النصوص والجداول يجب ترميزها إلى bytes
                    all_original_contents.append(original_content.encode('utf-8'))
                
                all_doc_ids.append(doc_id)

                # --- التقطيع الذكي للمحتوى المُثرى (الحل للمشكلة) ---
                enriched_content = chunk["enriched_content"]
                
                # إنشاء كائن Document من LangChain
                temp_doc = Document(
                    page_content=enriched_content,
                    metadata={
                        "doc_id": doc_id, # ربط كل قطعة بالمعرف الأصلي
                        "source_file": chunk["metadata"]["source_file"],
                        "tenant_id": chunk["metadata"]["tenant_id"],
                        "type": chunk["type"]
                    }
                )
                
                # استخدام القاطع لتقسيم المستند إلى قطع أصغر
                split_docs = text_splitter.split_documents([temp_doc])
                all_docs_for_embedding.extend(split_docs)

        if not all_docs_for_embedding:
            logger.warning("لم يتم العثور على محتوى للتخزين.")
            return

        logger.info(f"💾 بدء تخزين {len(all_original_contents)} قطعة محتوى أصلي و {len(all_docs_for_embedding)} قطعة متجهة...")

        # --- تخزين المحتوى الأصلي ---
        doc_store.mset(list(zip(all_doc_ids, all_original_contents)))
        logger.info("   > ✅ اكتمل تخزين المحتوى الأصلي في مخزن المستندات.")

        # --- تخزين المتجهات (مع شريط تقدم) ---
        vectorstore.add_documents(
            documents=tqdm(all_docs_for_embedding, desc="تضمين وتخزين المتجهات"),
            ids=[f"{doc.metadata['doc_id']}-{i}" for i, doc in enumerate(all_docs_for_embedding)] # إنشاء معرفات فريدة لكل قطعة
        )
        logger.info("   > ✅ اكتمل تخزين المتجهات في قاعدة البيانات.")

        # --- تحديث سجل الملفات المعالجة ---
        processed_log.extend(files_to_process)
        save_processed_files_log(processed_log)
        
        logger.info("\n🎉 اكتملت عملية التخزين بنجاح!")

    except Exception as e:
        logger.error(f"❌ حدث خطأ فادح أثناء عملية التخزين: {e}")

if __name__ == "__main__":
    run_ingestion()
