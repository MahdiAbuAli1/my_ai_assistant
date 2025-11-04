# project_core/processing/run_pipeline.py

import os
import logging
from datetime import datetime

from langchain.storage import LocalFileStore
from langchain.vectorstores import Chroma

from project_core.core.config import (
    DATA_SOURCES_DIR,
    LOGS_DIR,
    VECTORSTORE_PATH,
    DOCSTORE_PATH,
    COLLECTION_NAME,
    get_embeddings_model,
)
from project_core.processing.pipeline import process_document_elements

def setup_logging():
    """
    إعداد نظام التسجيل لحفظ المخرجات في ملف.
    """
    if not os.path.exists(LOGS_DIR):
        os.makedirs(LOGS_DIR)
    
    log_filename = datetime.now().strftime("pipeline_run_%Y-%m-%d_%H-%M-%S.log")
    log_filepath = os.path.join(LOGS_DIR, log_filename)

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(module)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filepath, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    logging.info(f"سيتم حفظ سجلات هذه العملية في الملف: {log_filepath}")

def main():
    """
    الدالة الرئيسية التي تمر على كل الملفات وتبني المخازن.
    """
    setup_logging()
    logger = logging.getLogger(__name__)

    all_documents = []
    all_doc_ids = []
    all_original_contents = []

    if not os.path.isdir(DATA_SOURCES_DIR):
        logger.error(f"مجلد المصادر '{DATA_SOURCES_DIR}' غير موجود. يرجى إنشاؤه ووضع الملفات بداخله.")
        return

    # تحديد الصيغ المدعومة التي يمكن لمكتبة unstructured التعامل معها
    supported_formats = ['.pdf', '.docx', '.doc', '.xlsx', '.xls', '.pptx', '.ppt', '.txt', '.md', '.html']

    logger.info("بدء مسح مجلدات المصادر للبحث عن ملفات للمعالجة...")
    # المرور على كل نظام (tenant) وملفاته
    for tenant_id in os.listdir(DATA_SOURCES_DIR):
        tenant_path = os.path.join(DATA_SOURCES_DIR, tenant_id)
        if os.path.isdir(tenant_path):
            logger.info(f"المسح داخل مجلد النظام: [{tenant_id}]")
            for filename in os.listdir(tenant_path):
                # التحقق مما إذا كان الملف ينتهي بإحدى الصيغ المدعومة
                if any(filename.lower().endswith(ext) for ext in supported_formats):
                    file_path = os.path.join(tenant_path, filename)
                    docs, ids, contents = process_document_elements(file_path, tenant_id)
                    all_documents.extend(docs)
                    all_doc_ids.extend(ids)
                    all_original_contents.extend(contents)
                else:
                    logger.warning(f"تجاهل الملف '{filename}' لأنه بصيغة غير مدعومة.")

    if not all_documents:
        logger.warning("لم يتم العثور على مستندات صالحة للمعالجة. انتهى.")
        return

    # إعداد مخزن المتجهات ومخزن المستندات
    vectorstore = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings_model(),
        persist_directory=VECTORSTORE_PATH,
    )
    doc_store = LocalFileStore(DOCSTORE_PATH)

    # إضافة البيانات إلى المخازن
    logger.info(f"بدء تخزين {len(all_documents)} عنصر في قواعد البيانات...")
    
    # إضافة الملخصات (الموجودة في page_content) إلى قاعدة المتجهات
    vectorstore.add_documents(documents=all_documents, ids=all_doc_ids)
    
    # إضافة العناصر الأصلية (نصوص، صور، جداول) إلى مخزن المستندات
    doc_store.mset(list(zip(all_doc_ids, all_original_contents)))

    logger.info("اكتمل بناء خط أنابيب معالجة البيانات بنجاح!")
    logger.info(f"تم حفظ قاعدة المتجهات في: '{VECTORSTORE_PATH}'")
    logger.info(f"تم حفظ العناصر الأصلية في: '{DOCSTORE_PATH}'")

if __name__ == "__main__":
    main()
