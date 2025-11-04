# # project_core/processing/2_run_enrichment.py

# import os
# import logging
# import json
# from datetime import datetime
# from tqdm import tqdm

# # --- استيراد المكتبات الضرورية ---
# from langchain.prompts import ChatPromptTemplate
# from langchain.schema.output_parser import StrOutputParser

# # --- استيراد الوحدات المخصصة من المشروع ---
# from project_core.core.config import (
#     get_text_enrichment_llm,
#     get_multimodal_llm,
#     ENABLE_PROCESSING_ENRICHMENT,
#     BASE_DIR
# )

# # --- إعداد نظام التسجيل ---
# LOGS_DIR = os.path.join(BASE_DIR, "logs")
# if not os.path.exists(LOGS_DIR): os.makedirs(LOGS_DIR)
# log_filename = datetime.now().strftime(f"enrichment_run_%Y-%m-%d_%H-%M-%S.log")
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(name)s - %(message)s', handlers=[logging.FileHandler(os.path.join(LOGS_DIR, log_filename), encoding='utf-8'), logging.StreamHandler()])
# logger = logging.getLogger("enrichment_pipeline")

# # --- تعريف مجلدات الإدخال والإخراج ---
# INTERMEDIATE_DIR = os.path.join(BASE_DIR, "intermediate_outputs")
# ENRICHED_DIR = os.path.join(BASE_DIR, "enriched_outputs")
# if not os.path.exists(ENRICHED_DIR): os.makedirs(ENRICHED_DIR)

# # --- تهيئة نماذج وسلاسل المعالجة مع "الوضع الآمن" وقوالب محسّنة ---
# try:
#     enrichment_llm = get_text_enrichment_llm().with_config({"request_timeout": 300})
#     multimodal_llm = get_multimodal_llm().with_config({"request_timeout": 300})

#     # --- القالب المحصّن لإثراء النصوص والجداول ---
#     enrichment_prompt = ChatPromptTemplate.from_template(
#         """
#         أنت خبير في تنظيم المعلومات. مهمتك هي إعادة هيكلة النص التالي ليكون سهل الفهم ومثالياً لمحرك بحث.
#         استخدم العناوين الواضحة والقوائم النقطية.
#         إذا كان النص يصف خطوات، رقمها.
#         إذا كان يحتوي على تعريفات، أبرزها.

#         النص الأصلي:
#         ---
#         {text}
#         ---

#         النسخة المنظمة والمُثراة باللغة العربية:
#         """
#     )
#     enrichment_chain = enrichment_prompt | enrichment_llm | StrOutputParser()

#     # --- القالب المحصّن والمفصّل لوصف الصور ---
#     image_summarize_prompt = ChatPromptTemplate.from_messages(
#         [("user", [
#             {"type": "text", "text": """
#             أنت خبير تحليل واجهات وتصاميم. صف هذه الصورة كأنك تشرحها لشخص كفيف. كن دقيقًا جدًا.
#             1.  **ابدأ بالوصف العام:** ما هو نوع هذه الصورة (واجهة تطبيق، مخطط، شعار)؟
#             2.  **حلل الهيكل:** صف التخطيط (أعلى، وسط، أسفل).
#             3.  **صف العناصر التفاعلية:** اذكر كل زر، أيقونة، قائمة، أو حقل إدخال. صف شكله، لونه، النص المكتوب عليه، وموقعه الدقيق (مثال: 'زر أزرق مستدير عليه كلمة "حفظ" في الزاوية السفلية اليمنى').
#             4.  **اقرأ كل النصوص:** اكتب كل نص تراه في الصورة كما هو.
#             5.  **صف العناصر غير التفاعلية:** اذكر أي صور، شعارات، أو رسوم بيانية أخرى.
#             """},
#             {"type": "image_url", "image_url": "data:image/jpeg;base64,{image_base64}"},
#         ])]
#     )
#     image_summarize_chain = image_summarize_prompt | multimodal_llm | StrOutputParser()

# except Exception as e:
#     logger.error(f"فشل كارثي في تهيئة نماذج اللغة: {e}")
#     enrichment_chain, image_summarize_chain = None, None

# def run_enrichment():
#     logger.info("="*50 + "\n🚀 بدء مرحلة الإثراء والوصف (النسخة القوية)...\n" + "="*50)

#     if not ENABLE_PROCESSING_ENRICHMENT:
#         logger.warning("تم تعطيل مرحلة الإثراء في ملف الإعدادات. سيتم تخطي هذه المرحلة.")
#         return

#     if not all([enrichment_chain, image_summarize_chain]):
#         logger.error("لم يتم تهيئة نماذج اللغة بنجاح. لا يمكن المتابعة.")
#         return

#     files_to_process = [f for f in os.listdir(INTERMEDIATE_DIR) if f.endswith(".json")]
    
#     for filename in tqdm(files_to_process, desc="معالجة الملفات"):
#         input_path = os.path.join(INTERMEDIATE_DIR, filename)
#         logger.info(f"\n--- بدء معالجة الملف الوسيط: {filename} ---")

#         with open(input_path, 'r', encoding='utf-8') as f:
#             data = json.load(f)

#         texts = data.get("extracted_texts", [])
#         tables_html = data.get("extracted_tables_html", [])
#         images_base64 = data.get("extracted_images_base64", [])

#         final_chunks = []
#         source_file = data.get("source_file")
#         tenant_id = data.get("tenant_id")

#         # --- معالجة النصوص ---
#         if texts:
#             try:
#                 enriched_texts = enrichment_chain.batch(tqdm(texts, desc=f"إثراء نصوص {filename[:15]}..."), {"max_concurrency": 5})
#                 for i, original_text in enumerate(texts):
#                     final_chunks.append({
#                         "type": "text",
#                         "original_content": original_text,
#                         "enriched_content": enriched_texts[i],
#                         "metadata": {"source_file": source_file, "tenant_id": tenant_id}
#                     })
#             except Exception as e:
#                 logger.error(f"خطأ أثناء إثراء النصوص: {e}. سيتم استخدام المحتوى الأصلي.")
#                 for text in texts: final_chunks.append({"type": "text", "original_content": text, "enriched_content": text, "metadata": {"source_file": source_file, "tenant_id": tenant_id}})

#         # --- معالجة الجداول ---
#         if tables_html:
#             try:
#                 enriched_tables = enrichment_chain.batch(tqdm(tables_html, desc=f"إثراء جداول {filename[:15]}..."), {"max_concurrency": 5})
#                 for i, original_table in enumerate(tables_html):
#                     final_chunks.append({
#                         "type": "table",
#                         "original_content": original_table,
#                         "enriched_content": enriched_tables[i],
#                         "metadata": {"source_file": source_file, "tenant_id": tenant_id}
#                     })
#             except Exception as e:
#                  logger.error(f"خطأ أثناء إثراء الجداول: {e}. سيتم استخدام المحتوى الأصلي.")
#                  for table in tables_html: final_chunks.append({"type": "table", "original_content": table, "enriched_content": table, "metadata": {"source_file": source_file, "tenant_id": tenant_id}})

#         # --- معالجة الصور ---
#         if images_base64:
#             for i, img_b64 in enumerate(tqdm(images_base64, desc=f"وصف صور {filename[:15]}...")):
#                 try:
#                     description = image_summarize_chain.invoke({"image_base64": img_b64})
#                     final_chunks.append({
#                         "type": "image",
#                         "original_content": img_b64,
#                         "enriched_content": description,
#                         "metadata": {"source_file": source_file, "tenant_id": tenant_id, "image_index": i}
#                     })
#                 except Exception as e:
#                     logger.error(f"خطأ أثناء وصف الصورة رقم {i}: {e}")
#                     final_chunks.append({"type": "image", "original_content": img_b64, "enriched_content": "فشل وصف الصورة.", "metadata": {"source_file": source_file, "tenant_id": tenant_id, "image_index": i}})

#         # --- حفظ النتائج النهائية المنظمة ---
#         output_path = os.path.join(ENRICHED_DIR, filename)
#         with open(output_path, 'w', encoding='utf-8') as f:
#             json.dump(final_chunks, f, ensure_ascii=False, indent=4)
        
#         logger.info(f"✅ اكتمل إثراء الملف {filename}. تم حفظ {len(final_chunks)} قطعة معلومات منظمة في: {output_path}")

# if __name__ == "__main__":
#     run_enrichment()
# project_core/processing/2_run_enrichment.py

import os
import logging
import json
from datetime import datetime
from tqdm import tqdm
import time

# --- استيراد المكتبات الضرورية ---
from langchain.prompts import ChatPromptTemplate
from langchain.schema.output_parser import StrOutputParser

# --- استيراد الوحدات المخصصة من المشروع ---
from project_core.core.config import (
    get_text_enrichment_llm,
    get_multimodal_llm,
    ENABLE_PROCESSING_ENRICHMENT,
    BASE_DIR
)

# --- إعداد نظام التسجيل ---
LOGS_DIR = os.path.join(BASE_DIR, "logs")
if not os.path.exists(LOGS_DIR): os.makedirs(LOGS_DIR)
log_filename = datetime.now().strftime(f"enrichment_run_%Y-%m-%d_%H-%M-%S.log")
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(name)s - %(message)s', handlers=[logging.FileHandler(os.path.join(LOGS_DIR, log_filename), encoding='utf-8'), logging.StreamHandler()])
logger = logging.getLogger("enrichment_pipeline")

# --- تعريف مجلدات الإدخال والإخراج ---
INTERMEDIATE_DIR = os.path.join(BASE_DIR, "intermediate_outputs")
ENRICHED_DIR = os.path.join(BASE_DIR, "enriched_outputs")
if not os.path.exists(ENRICHED_DIR): os.makedirs(ENRICHED_DIR)

# --- تهيئة نماذج وسلاسل المعالجة مع "الوضع الآمن" وقوالب محسّنة ---
try:
    # إضافة مهلة زمنية (timeout) لمنع التجمد
    enrichment_llm = get_text_enrichment_llm().with_config({"request_timeout": 300}) # 5 دقائق
    multimodal_llm = get_multimodal_llm().with_config({"request_timeout": 300}) # 5 دقائق

    # --- القالب المحصّن لإثراء النصوص والجداول ---
    enrichment_prompt = ChatPromptTemplate.from_template(
        """
        أنت خبير في تنظيم المعلومات. مهمتك هي إعادة هيكلة النص التالي ليكون سهل الفهم ومثالياً لمحرك بحث.
        استخدم العناوين الواضحة والقوائم النقطية.
        إذا كان النص يصف خطوات، رقمها.
        إذا كان يحتوي على تعريفات، أبرزها.

        النص الأصلي:
        ---
        {text}
        ---

        النسخة المنظمة والمُثراة باللغة العربية:
        """
    )
    enrichment_chain = enrichment_prompt | enrichment_llm | StrOutputParser()

    # --- القالب المحصّن والمفصّل لوصف الصور ---
    image_summarize_prompt = ChatPromptTemplate.from_messages(
        [("user", [
            {"type": "text", "text": """
            أنت خبير تحليل واجهات وتصاميم. صف هذه الصورة كأنك تشرحها لشخص كفيف. كن دقيقًا جدًا.
            1.  **ابدأ بالوصف العام:** ما هو نوع هذه الصورة (واجهة تطبيق، مخطط، شعار)؟
            2.  **حلل الهيكل:** صف التخطيط (أعلى، وسط، أسفل).
            3.  **صف العناصر التفاعلية:** اذكر كل زر، أيقونة، قائمة، أو حقل إدخال. صف شكله، لونه، النص المكتوب عليه، وموقعه الدقيق (مثال: 'زر أزرق مستدير عليه كلمة "حفظ" في الزاوية السفلية اليمنى').
            4.  **اقرأ كل النصوص:** اكتب كل نص تراه في الصورة كما هو.
            5.  **صف العناصر غير التفاعلية:** اذكر أي صور، شعارات، أو رسوم بيانية أخرى.
            """},
            {"type": "image_url", "image_url": "data:image/jpeg;base64,{image_base64}"},
        ])]
    )
    image_summarize_chain = image_summarize_prompt | multimodal_llm | StrOutputParser()

except Exception as e:
    logger.error(f"فشل كارثي في تهيئة نماذج اللغة: {e}")
    enrichment_chain, image_summarize_chain = None, None

# --- دالة المعالجة بالدفعات الصغيرة ---
def process_in_mini_batches(chain, items, batch_size, desc):
    """
    يعالج قائمة من العناصر في دفعات صغيرة للتحكم في الموارد.
    """
    results = []
    # التأكد من أن items هي قائمة من القواميس
    input_list = [{"text": item} if isinstance(item, str) else item for item in items]

    for i in tqdm(range(0, len(input_list), batch_size), desc=desc):
        batch = input_list[i:i + batch_size]
        try:
            # استخدام .batch للدفعات الصغيرة
            batch_results = chain.batch(batch, {"max_concurrency": 5})
            results.extend(batch_results)
        except Exception as e:
            logger.error(f"حدث خطأ في معالجة دفعة: {e}. سيتم معالجة العناصر بشكل فردي.")
            # خطة بديلة: المعالجة الفردية في حالة فشل الدفعة
            for item in batch:
                try:
                    result = chain.invoke(item)
                    results.append(result)
                except Exception as individual_e:
                    logger.error(f"فشل معالجة عنصر فردي: {individual_e}")
                    # إذا فشل العنصر الفردي، نستخدم المحتوى الأصلي
                    original_text = item.get('text', '') # الحصول على النص الأصلي من القاموس
                    results.append(original_text)
    return results

def run_enrichment():
    """
    الدالة الرئيسية لتشغيل مرحلة الإثراء.
    """
    logger.info("="*50 + "\n🚀 بدء مرحلة الإثراء (نسخة الدفعات الصغيرة)...\n" + "="*50)

    if not ENABLE_PROCESSING_ENRICHMENT:
        logger.warning("تم تعطيل مرحلة الإثراء في ملف الإعدادات. سيتم تخطي هذه المرحلة.")
        return

    if not all([enrichment_chain, image_summarize_chain]):
        logger.error("فشل تهيئة نماذج اللغة. لا يمكن المتابعة.")
        return

    files_to_process = [f for f in os.listdir(INTERMEDIATE_DIR) if f.endswith(".json")]
    
    for filename in tqdm(files_to_process, desc="معالجة الملفات الإجمالية"):
        input_path = os.path.join(INTERMEDIATE_DIR, filename)
        logger.info(f"\n--- بدء معالجة الملف: {filename} ---")

        with open(input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        texts = data.get("extracted_texts", [])
        tables_html = data.get("extracted_tables_html", [])
        images_base64 = data.get("extracted_images_base64", [])

        final_chunks = []
        source_file = data.get("source_file")
        tenant_id = data.get("tenant_id")
        
        # --- معالجة النصوص بالدفعات الصغيرة ---
        if texts:
            enriched_texts = process_in_mini_batches(enrichment_chain, texts, 10, f"إثراء نصوص {filename[:10]}")
            for i, original_text in enumerate(texts):
                final_chunks.append({
                    "type": "text",
                    "original_content": original_text,
                    "enriched_content": enriched_texts[i],
                    "metadata": {"source_file": source_file, "tenant_id": tenant_id}
                })

        # --- معالجة الجداول بالدفعات الصغيرة ---
        if tables_html:
            enriched_tables = process_in_mini_batches(enrichment_chain, tables_html, 10, f"إثراء جداول {filename[:10]}")
            for i, original_table in enumerate(tables_html):
                final_chunks.append({
                    "type": "table",
                    "original_content": original_table,
                    "enriched_content": enriched_tables[i],
                    "metadata": {"source_file": source_file, "tenant_id": tenant_id}
                })

        # --- معالجة الصور (بشكل فردي لأنها ثقيلة) ---
        if images_base64:
            for i, img_b64 in enumerate(tqdm(images_base64, desc=f"وصف صور {filename[:10]}")):
                try:
                    # نمرر قاموسًا يتوافق مع قالب الأوامر
                    description = image_summarize_chain.invoke({"image_base64": img_b64})
                    final_chunks.append({
                        "type": "image",
                        "original_content": img_b64,
                        "enriched_content": description,
                        "metadata": {"source_file": source_file, "tenant_id": tenant_id, "image_index": i}
                    })
                except Exception as e:
                    logger.error(f"خطأ أثناء وصف الصورة رقم {i}: {e}")
                    final_chunks.append({
                        "type": "image",
                        "original_content": img_b64,
                        "enriched_content": "فشل وصف الصورة.",
                        "metadata": {"source_file": source_file, "tenant_id": tenant_id, "image_index": i}
                    })

        # --- حفظ النتائج النهائية المنظمة ---
        output_path = os.path.join(ENRICHED_DIR, filename)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(final_chunks, f, ensure_ascii=False, indent=4)
        
        logger.info(f"✅ اكتمل إثراء الملف {filename}. تم حفظ {len(final_chunks)} قطعة معلومات منظمة.")

if __name__ == "__main__":
    run_enrichment()
