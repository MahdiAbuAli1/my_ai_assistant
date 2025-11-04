# project_core/processing/pipeline.py

import os
import uuid
import base64
import logging
from typing import List, Tuple, Dict, Any

from langchain.docstore.document import Document
from langchain.prompts import ChatPromptTemplate
from langchain.schema.output_parser import StrOutputParser
# --- تعديل الاستيرادات لتشمل الخيارات المتقدمة ---
from unstructured.partition.pdf import partition_pdf
from unstructured.partition.auto import partition
from unstructured.documents.elements import CompositeElement, Table

# استيراد الإعدادات والنماذج من ملف config.py
from project_core.core.config import (
    get_text_enrichment_llm,
    get_multimodal_llm,
    ENABLE_PROCESSING_ENRICHMENT,
)

logger = logging.getLogger("pipeline")

# --- تهيئة النماذج وسلاسل المعالجة (Chains) ---
# (هذا الجزء يبقى كما هو تمامًا)
try:
    enrichment_llm = get_text_enrichment_llm()
    multimodal_llm = get_multimodal_llm()

    # 1. سلسلة لإثراء وتنظيم النصوص
    enrichment_prompt_template = ChatPromptTemplate.from_template(
        """
        أنت خبير في تنظيم المعلومات. اقرأ النص التالي وقم بإعادة صياغته ليكون أكثر وضوحًا وتركيزًا على المعلومات الأساسية.
        أبرز النقاط الهامة والخطوات والإجراءات. هدفك هو جعل هذا النص مثاليًا للبحث والاسترجاع لاحقًا.
        
        النص الأصلي:
        ---
        {text}
        ---
        
        النص المُنظم والمُثرى باللغة العربية:
        """
    )
    enrichment_chain = enrichment_prompt_template | enrichment_llm | StrOutputParser()

    # 2. سلسلة لوصف الصور
    image_summarize_prompt_template = ChatPromptTemplate.from_messages(
        [
            (
                "user",
                [
                    {"type": "text", "text": "صف هذه الصورة بالتفصيل. ركز على أي نصوص، أيقونات، أزرار، أو بيانات ظاهرة. هذا الوصف سيستخدم للبحث عن الصورة لاحقًا."},
                    {"type": "image_url", "image_url": "data:image/jpeg;base64,{image_base64}"},
                ],
            )
        ]
    )
    image_summarize_chain = image_summarize_prompt_template | multimodal_llm | StrOutputParser()

except Exception as e:
    logger.error(f"فشل في تهيئة نماذج اللغة أو سلاسل المعالجة: {e}")
    enrichment_chain = None
    image_summarize_chain = None


# --- الدوال الرئيسية للمعالجة ---

def image_summarize(img_base64: str) -> str:
    """ يستدعي سلسلة وصف الصور. """
    if not image_summarize_chain:
        raise RuntimeError("سلسلة وصف الصور لم يتم تهيئتها بنجاح.")
    return image_summarize_chain.invoke({"image_base64": img_base64})


def process_document_elements(file_path: str, tenant_id: str) -> Tuple[List[Document], List[str], List[str]]:
    """
    يعالج ملفًا واحدًا: يستخلص، يثري، ويجهز البيانات للتخزين.
    يستخدم الطريقة المتقدمة للملفات من نوع PDF.
    """
    logger.info(f"بدء معالجة الملف: {os.path.basename(file_path)} للنظام: [{tenant_id}]")
    
    raw_elements = []
    try:
        # --- تطبيق المنطق المتقدم من الفيديو ---
        # إذا كان الملف PDF، استخدم الخيارات المتقدمة للحصول على أفضل جودة
        if file_path.lower().endswith(".pdf"):
            logger.info("تم اكتشاف ملف PDF. استخدام استراتيجية الاستخلاص المتقدمة (hi_res).")
            raw_elements = partition_pdf(
                filename=file_path,
                # استراتيجية عالية الدقة ضرورية للجداول والصور
                strategy="hi_res",
                # تفعيل استخلاص الجداول
                infer_table_structure=True,
                # تفعيل التقطيع الذكي حسب العناوين
                chunking_strategy="by_title",
                max_characters=4000,
                new_after_n_chars=3800,
                combine_text_under_n_chars=2000,
                # استخلاص الصور وتضمينها مباشرة في البيانات
                extract_images_in_pdf=False, # الطريقة القديمة، نستخدم الجديدة
                extract_image_block_to_payload=True,
                extract_image_block_types=["Image", "Table"], # استخراج الجداول كصور أيضًا إذا لزم الأمر
                languages=["ara", "eng"]
            )
        else:
            # للملفات الأخرى (Word, Txt, Excel)، استخدم الطريقة العامة
            logger.info(f"تم اكتشاف ملف من نوع آخر. استخدام استراتيجية الاستخلاص العامة.")
            raw_elements = partition(file_path, strategy="auto", languages=["ara", "eng"])

    except Exception as e:
        logger.error(f"فشل استخلاص الملف {file_path}. الخطأ: {e}")
        return [], [], []

    # --- فصل العناصر إلى نصوص، جداول بصيغة HTML، وصور ---
    texts, tables_html, images_base64 = [], [], []
    for element in raw_elements:
        if isinstance(element, CompositeElement):
            # العناصر المجمعة (chunks) الناتجة عن by_title تعتبر نصوصًا
            texts.append(element.text)
        elif isinstance(element, Table):
            # الجداول يتم التعامل معها بشكل خاص
            if element.metadata.text_as_html:
                logger.info("تم العثور على جدول بصيغة HTML.")
                tables_html.append(element.metadata.text_as_html)
            else:
                texts.append(element.text) # إذا لم يكن هناك HTML، تعامل معه كنص عادي
        elif 'image_base64' in element.metadata:
            # الصور المستخرجة من PDF باستخدام hi_res تكون في metadata
            logger.info("تم العثور على صورة من خلال metadata.")
            images_base64.append(element.metadata.image_base64)
    
    logger.info(f"[الاستخلاص المتقدم] تم العثور على: {len(texts)} قطعة نص، {len(tables_html)} جدول HTML، {len(images_base64)} صورة.")

    # --- باقي الكود يبقى كما هو (الإثراء، التجميع، والتجهيز) ---
    # (لا يوجد أي تغيير هنا، سيتم تطبيق الإثراء على النصوص والجداول المستخرجة)
    
    if ENABLE_PROCESSING_ENRICHMENT:
        logger.info("[الإثراء] بدء إثراء النصوص والجداول ووصف الصور...")
        text_enriched = enrichment_chain.batch([{"text": t} for t in texts], {"max_concurrency": 5}) if texts and enrichment_chain else texts
        table_enriched = enrichment_chain.batch([{"text": t} for t in tables_html], {"max_concurrency": 5}) if tables_html and enrichment_chain else tables_html
        image_summaries = [image_summarize(img) for img in images_base64] if images_base64 and image_summarize_chain else ["وصف الصورة غير متاح" for _ in images_base64]
        
        logger.info(f"تم إثراء/وصف {len(text_enriched)} قطعة نص، {len(table_enriched)} جدول، و {len(image_summaries)} صورة.")
    else:
        logger.warning("[الإثراء] تم تعطيل مرحلة الإثراء. سيتم استخدام المحتوى الأصلي.")
        text_enriched = texts
        table_enriched = tables_html
        image_summaries = ["صورة من المستند" for _ in images_base64]

    # تجميع كل المحتوى المُثرى (للتضمين) والمحتوى الأصلي (للتخزين)
    documents_for_embedding = []
    doc_ids = []
    original_contents = []

    all_enriched_content = text_enriched + table_enriched + image_summaries
    all_original_content = texts + tables_html + images_base64
    
    if len(all_enriched_content) != len(all_original_content):
        logger.error("حدث عدم تطابق بين عدد العناصر المثرية والأصلية. إلغاء المعالجة لهذا الملف.")
        return [], [], []

    for i, enriched_content in enumerate(all_enriched_content):
        doc_id = str(uuid.uuid4())
        doc = Document(
            page_content=enriched_content,
            metadata={
                "doc_id": doc_id,
                "tenant_id": tenant_id,
                "source_file": os.path.basename(file_path),
            },
        )
        documents_for_embedding.append(doc)
        doc_ids.append(doc_id)
        original_contents.append(all_original_content[i])

    logger.info(f"تم تجهيز {len(documents_for_embedding)} عنصر للتخزين.")
    return documents_for_embedding, doc_ids, original_contents
