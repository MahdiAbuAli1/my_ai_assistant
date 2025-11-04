# project_core/processing/pipeline.py

import os
import uuid
import base64
import logging
import io
from typing import List, Tuple

# --- استيراد المكتبات الأساسية ---
from langchain.docstore.document import Document
from langchain.prompts import ChatPromptTemplate
from langchain.schema.output_parser import StrOutputParser
from unstructured.partition.pdf import partition_pdf
from unstructured.partition.auto import partition
from unstructured.documents.elements import CompositeElement, Table, Image
from pdf2image import convert_from_path

# --- استيراد الوحدات المخصصة من المشروع ---
from project_core.core.config import (
    get_text_enrichment_llm,
    get_multimodal_llm,
    ENABLE_PROCESSING_ENRICHMENT,
)

logger = logging.getLogger("pipeline")

# --- تهيئة النماذج وسلاسل المعالجة (Chains) ---
try:
    enrichment_llm = get_text_enrichment_llm()
    multimodal_llm = get_multimodal_llm()

    # القالب "الذكي" لإثراء النصوص
    enrichment_prompt_template = ChatPromptTemplate.from_template(
        """
        أنت محلل معلومات خبير. مهمتك هي تحويل النص التالي إلى ملخص منظم ومُثرى بالمعلومات.
        ركز على استخراج وتوضيح:
        1.  الخطوات والإجراءات (مثال: 'الخطوة 1: اضغط على زر...').
        2.  الأوامر أو الأكواد البرمجية.
        3.  التعريفات والمفاهيم الأساسية.
        4.  الأرقام والبيانات الهامة.
        
        هدفنا هو إنشاء نسخة من النص تكون مثالية لمحرك بحث دلالي.
        
        النص الأصلي:
        ---
        {text}
        ---
        
        الملخص المُنظم والمُثرى باللغة العربية:
        """
    )
    enrichment_chain = enrichment_prompt_template | enrichment_llm | StrOutputParser()

    # القالب "الدقيق" لوصف الصور
    image_summarize_prompt_template = ChatPromptTemplate.from_messages(
        [("user", [{"type": "text", "text": "أنت خبير في تحليل واجهات المستخدم. صف هذه الصورة بدقة متناهية. ركز على: 1. النصوص الظاهرة. 2. وصف الأيقونات وألوانها ومواقعها (مثال: 'أيقونة شمس صفراء في الزاوية العلوية اليمنى'). 3. وصف الأزرار وما هو مكتوب عليها. 4. أي رسوم بيانية أو بيانات معروضة. هذا الوصف سيستخدم لمساعدة مستخدم في التنقل داخل هذا النظام."}, {"type": "image_url", "image_url": "data:image/jpeg;base64,{image_base64}"},])]
    )
    image_summarize_chain = image_summarize_prompt_template | multimodal_llm | StrOutputParser()

except Exception as e:
    logger.error(f"فشل كارثي في تهيئة نماذج اللغة: {e}")
    enrichment_chain = None
    image_summarize_chain = None

# --- الدوال الرئيسية للمعالجة ---

def image_summarize(img_base64: str) -> str:
    if not image_summarize_chain: raise RuntimeError("سلسلة وصف الصور لم يتم تهيئتها بنجاح.")
    return image_summarize_chain.invoke({"image_base64": img_base64})

def process_document_elements(file_path: str, tenant_id: str) -> Tuple[List[Document], List[str], List[str]]:
    logger.info(f"بدء معالجة الملف: {os.path.basename(file_path)} للنظام: [{tenant_id}]")
    raw_elements = []
    try:
        # المرحلة 1: اختيار استراتيجية الاستخلاص المثلى
        if file_path.lower().endswith(".pdf"):
            logger.info("تم اكتشاف ملف PDF. استخدام استراتيجية الاستخلاص المتقدمة (hi_res).")
            raw_elements = partition_pdf(
                filename=file_path, strategy="hi_res", infer_table_structure=True,
                chunking_strategy="by_title", max_characters=4000, new_after_n_chars=3800,
                combine_text_under_n_chars=2000, extract_images_in_pdf=False,
                extract_image_block_to_payload=True, extract_image_block_types=["Image"],
                languages=["ara", "eng"]
            )
        else:
            logger.info(f"تم اكتشاف ملف من نوع آخر. استخدام استراتيجية الاستخلاص العامة.")
            raw_elements = partition(file_path, strategy="auto", languages=["ara", "eng"], chunking_strategy="basic")
    except Exception as e:
        logger.error(f"فشل استخلاص الملف {file_path}. الخطأ: {e}")
        return [], [], []

    # المرحلة 2: التصنيف الذكي للعناصر المستخرجة
    texts, tables_html, images_base64 = [], [], []
    for element in raw_elements:
        if isinstance(element, Table) and hasattr(element.metadata, 'text_as_html') and element.metadata.text_as_html:
            tables_html.append(element.metadata.text_as_html)
        elif isinstance(element, Image) and hasattr(element, 'image_bytes'):
            images_base64.append(base64.b64encode(element.image_bytes).decode('utf-8'))
        elif hasattr(element, 'metadata') and hasattr(element.metadata, 'image_base64') and element.metadata.image_base64:
            images_base64.append(element.metadata.image_base64)
        else:
            if len(str(element).strip()) > 20:
                texts.append(str(element))
    
    logger.info(f"[الاستخلاص الأساسي] تم العثور على: {len(texts)} قطعة نص، {len(tables_html)} جدول HTML، {len(images_base64)} صورة.")

    # --- الخطة البديلة القوية لاستخلاص صور PDF ---
    if file_path.lower().endswith(".pdf") and not images_base64:
        logger.warning("لم يتم استخراج صور من PDF بالطريقة الأساسية. تفعيل الخطة البديلة: تحويل الصفحات إلى صور.")
        try:
            pil_images = convert_from_path(file_path)
            for img in pil_images:
                buffer = io.BytesIO()
                img.save(buffer, format="JPEG")
                images_base64.append(base64.b64encode(buffer.getvalue()).decode('utf-8'))
            logger.info(f"الخطة البديلة نجحت: تم استخلاص {len(pil_images)} صورة من صفحات الـ PDF.")
        except Exception as e:
            logger.error(f"فشلت الخطة البديلة لتحويل PDF إلى صور. الخطأ: {e}")

    logger.info(f"[الاستخلاص النهائي] المجموع: {len(texts)} قطعة نص، {len(tables_html)} جدول HTML، {len(images_base64)} صورة.")

    # المرحلة 3: الإثراء والتنظيم الدقيق
    if ENABLE_PROCESSING_ENRICHMENT:
        logger.info("[الإثراء] بدء إثراء النصوص والجداول ووصف الصور...")
        text_enriched = enrichment_chain.batch([{"text": t} for t in texts], {"max_concurrency": 5}) if texts and enrichment_chain else texts
        table_enriched = enrichment_chain.batch([{"text": t} for t in tables_html], {"max_concurrency": 5}) if tables_html and enrichment_chain else tables_html
        image_summaries = [image_summarize(img) for img in images_base64] if images_base64 and image_summarize_chain else ["وصف الصورة غير متاح" for _ in images_base64]
        logger.info(f"تم إثراء/وصف {len(text_enriched)} قطعة نص، {len(table_enriched)} جدول، و {len(image_summaries)} صورة.")
    else:
        logger.warning("[الإثراء] تم تعطيل مرحلة الإثراء. سيتم استخدام المحتوى الأصلي.")
        text_enriched, table_enriched, image_summaries = texts, tables_html, ["صورة من المستند" for _ in images_base64]

    # المرحلة 4: التجميع النهائي والتحقق من السلامة
    documents_for_embedding, doc_ids, original_contents = [], [], []
    all_enriched_content = text_enriched + table_enriched + image_summaries
    all_original_content = texts + tables_html + images_base64
    
    if len(all_enriched_content) != len(all_original_content):
        logger.error("خطأ حرج: عدم تطابق بين عدد العناصر المثرية والأصلية. إلغاء المعالجة لهذا الملف.")
        return [], [], []

    for i, enriched_content in enumerate(all_enriched_content):
        doc_id = str(uuid.uuid4())
        doc = Document(page_content=enriched_content, metadata={"doc_id": doc_id, "tenant_id": tenant_id, "source_file": os.path.basename(file_path)})
        documents_for_embedding.append(doc)
        # المحتوى الأصلي يجب أن يكون bytes للتخزين
        original_content = all_original_content[i]
        if isinstance(original_content, str):
            original_contents.append(original_content.encode('utf-8'))
        else: # يفترض أن يكون bytes بالفعل
             original_contents.append(original_content)
        doc_ids.append(doc_id)

    logger.info(f"اكتملت المعالجة بنجاح. تم تجهيز {len(documents_for_embedding)} عنصر للتخزين.")
    return documents_for_embedding, doc_ids, original_contents
