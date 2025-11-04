# project_core/processing/test_image_description.py

import os
import json
import logging

# --- استيراد الوحدات الضرورية ---
from project_core.core.config import BASE_DIR
from langchain.prompts import ChatPromptTemplate
from langchain.schema.output_parser import StrOutputParser
from project_core.core.config import get_multimodal_llm

# --- إعداد أساسي للسجلات لرؤية أي أخطاء ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("image_test")

# --- تعريف المسارات ---
# اختر ملف JSON الذي يحتوي على صور لاختباره
# يمكنك تغيير هذا الاسم لاختبار ملفات مختلفة
TEST_JSON_FILE = "perfume_shop_01_project.json" 
INTERMEDIATE_DIR = os.path.join(BASE_DIR, "intermediate_outputs")
JSON_FILE_PATH = os.path.join(INTERMEDIATE_DIR, TEST_JSON_FILE)

def test_single_image_description():
    logger.info("="*50)
    logger.info("🚀 بدء اختبار وصف صورة واحدة...")
    logger.info("="*50)

    # 1. تحميل النموذج وسلسلة المعالجة
    try:
        multimodal_llm = get_multimodal_llm().with_config({"request_timeout": 300})
        image_summarize_prompt = ChatPromptTemplate.from_messages(
            [("user", [{"type": "text", "text": "صف هذه الصورة بدقة متناهية. ركز على كل التفاصيل المرئية، بما في ذلك النصوص، الأيقونات، والألوان."}, {"type": "image_url", "image_url": "data:image/jpeg;base64,{image_base64}"},])]
        )
        image_summarize_chain = image_summarize_prompt | multimodal_llm | StrOutputParser()
        logger.info("✅ تم تهيئة نموذج وصف الصور بنجاح.")
    except Exception as e:
        logger.error(f"❌ فشل في تهيئة نموذج اللغة: {e}")
        return

    # 2. قراءة ملف JSON واختيار صورة واحدة
    try:
        with open(JSON_FILE_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        images_base64 = data.get("extracted_images_base64", [])
        if not images_base64:
            logger.warning(f"لم يتم العثور على صور في الملف: {TEST_JSON_FILE}")
            return
            
        # اختر الصورة الأولى للاختبار
        first_image_b64 = images_base64[0]
        logger.info(f"🔬 تم اختيار الصورة الأولى من ملف '{TEST_JSON_FILE}' للاختبار.")
        
    except Exception as e:
        logger.error(f"❌ فشل في قراءة ملف JSON: {e}")
        return

    # 3. استدعاء النموذج وطباعة النتيجة
    try:
        logger.info("🧠 يتم الآن إرسال الصورة إلى النموذج للوصف... (قد يستغرق هذا بضع ثوانٍ)")
        description = image_summarize_chain.invoke({"image_base64": first_image_b64})
        
        logger.info("="*50)
        logger.info("🎉 نجح الاختبار! هذا هو الوصف الذي تم إنشاؤه:")
        logger.info("="*50)
        print(description) # طباعة الوصف مباشرة لرؤيته بوضوح
        
    except Exception as e:
        logger.error(f"❌ فشل استدعاء النموذج. الخطأ: {e}")

if __name__ == "__main__":
    test_single_image_description()
