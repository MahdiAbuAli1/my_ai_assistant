# project_core/processing/pipeline.py

import os
import uuid
import base64
import logging
from typing import List, Tuple, Dict, Any

from langchain.prompts import ChatPromptTemplate
from langchain.schema.output_parser import StrOutputParser
from langchain.schema.runnable import RunnablePassthrough
from langchain.schema.document import Document
from unstructured.partition.pdf import partition_pdf

# استيراد الإعدادات والنماذج من ملف الإعدادات المركزي
from project_core.core.config import (
    get_text_llm,
    get_multimodal_llm,
)

# تهيئة النماذج
text_llm = get_text_llm()
multimodal_llm = get_multimodal_llm()
logger = logging.getLogger(__name__)

# --- سلاسل المعالجة (Chains) ---

# سلسلة لتلخيص النصوص والجداول
summarize_chain = (
    {"element": RunnablePassthrough()}
    | ChatPromptTemplate.from_template("لخص العنصر التالي من المستند:\n\n{element}\n\nالملخص:")
    | text_llm
    | StrOutputParser()
)

def image_summarize(img_base64: str) -> str:
    """
    يأخذ صورة بترميز base64 ويصفها باستخدام نموذج متعدد الوسائط.
    """
    prompt_text = "صف محتوى هذه الصورة بالتفصيل. ركز على أي نصوص، رسوم بيانية، أو بيانات تظهر فيها."
    msg = multimodal_llm.invoke(
        [
            {"type": "text", "text": prompt_text},
            {
                "type": "image_url",
                "image_url": f"data:image/jpeg;base64,{img_base64}",
            },
        ]
    )
    return msg.content

def process_document_elements(file_path: str, tenant_id: str) -> Tuple[List[Document], List[str]]:
    """
    يعالج ملفًا واحدًا: يستخلص، يلخص، ويجهز البيانات للتخزين.
    """
    logger.info(f"بدء معالجة الملف: {os.path.basename(file_path)} للنظام: [{tenant_id}]")

    # 1. الاستخلاص باستخدام unstructured مع تطبيق دقيق للمعلمات
    try:
        raw_elements = partition_pdf(
            filename=file_path,
            strategy="hi_res",
            infer_table_structure=True,
            extract_images_in_pdf=False, # المعلمة الجديدة هي extract_image_block_types
            extract_image_block_types=["Image", "Table"],
            extract_image_block_to_payload=True,
            chunking_strategy="by_title",
            max_characters=4000,
            new_after_n_chars=3800,
            combine_text_under_n_chars=2000,
            languages=["ara", "eng"], # تحديد اللغات لتحسين الدقة
        )
    except Exception as e:
        logger.error(f"فشل استخلاص الملف {file_path}. الخطأ: {e}")
        return [], []

    # 2. فصل العناصر إلى نصوص، جداول، وصور
    texts, tables, images = [], [], []
    for element in raw_elements:
        if "unstructured.documents.elements.CompositeElement" in str(type(element)):
            texts.append(str(element))
        elif "unstructured.documents.elements.Table" in str(type(element)):
            # استخلاص الجداول بصيغة HTML لتسهيل فهمها على النموذج
            if element.metadata.text_as_html:
                tables.append(element.metadata.text_as_html)
            else:
                tables.append(str(element))

    # استخلاص الصور بشكل منفصل من payload
    for element in raw_elements:
        if element.metadata.image_base64:
            images.append(element.metadata.image_base64)

    logger.info(f"[الاستخلاص] تم العثور على: {len(texts)} قطعة نص، {len(tables)} جدول، {len(images)} صورة.")

    # 3. تلخيص ووصف العناصر
    logger.info("[التلخيص] بدء تلخيص النصوص والجداول ووصف الصور...")
    text_summaries = summarize_chain.batch(texts, {"max_concurrency": 5}) if texts else []
    table_summaries = summarize_chain.batch(tables, {"max_concurrency": 5}) if tables else []
    image_summaries = [image_summarize(img) for img in images] if images else []
    
    logger.info(f"تم تلخيص {len(text_summaries)} قطعة نص.")
    logger.info(f"تم تلخيص {len(table_summaries)} جدول.")
    logger.info(f"تم وصف {len(image_summaries)} صورة.")

    # 4. تجميع البيانات لـ MultiVectorRetriever
    documents: List[Document] = []
    doc_ids: List[str] = []
    original_contents: List[str] = []

    # دالة مساعدة لتجنب تكرار الكود
    def add_to_collection(summary: str, original_content: str, content_type: str):
        doc_id = str(uuid.uuid4())
        # الملخص يذهب إلى page_content ليتم تضمينه
        doc = Document(
            page_content=summary,
            metadata={"tenant_id": tenant_id, "type": content_type, "doc_id": doc_id}
        )
        documents.append(doc)
        doc_ids.append(doc_id)
        original_contents.append(original_content)

    for summary, content in zip(text_summaries, texts):
        add_to_collection(summary, content, "text")
    for summary, content in zip(table_summaries, tables):
        add_to_collection(summary, content, "table")
    for summary, content in zip(image_summaries, images):
        add_to_collection(summary, content, "image")

    return documents, doc_ids, original_contents
