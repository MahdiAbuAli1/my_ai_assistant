# project_core/api/main.py

import logging
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
from typing import List

# --- استيراد الوحدات المخصصة ---
# لاحظ أننا نستورد المتغير 'retriever' الذي تم تهيئته بالفعل
from project_core.core.retrieval import retriever
from project_core.core.config import get_generative_llm # سنحتاج إلى هذا النموذج الآن

# --- إعداد التطبيق والمسجل ---
app = FastAPI(
    title="My AI Assistant API",
    description="واجهة برمجة تطبيقات للتحدث مع المساعد الذكي متعدد الأنظمة.",
    version="1.0.0",
)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- نماذج البيانات للطلبات والاستجابات ---
class QueryRequest(BaseModel):
    question: str
    tenant_id: str

class DocumentResponse(BaseModel):
    content: str
    metadata: dict

# --- تهيئة النموذج اللغوي الكبير ---
try:
    # سيتم تنزيل هذا النموذج عند أول تشغيل إذا لم يكن موجودًا
    generative_llm = get_generative_llm()
    logger.info("✅ تم تهيئة النموذج اللغوي الكبير بنجاح.")
except Exception as e:
    logger.error(f"❌ فشل في تهيئة النموذج اللغوي الكبير: {e}")
    generative_llm = None

# --- نقطة النهاية الرئيسية للاستعلام ---
@app.post("/ask", response_model=List[DocumentResponse])
async def ask_assistant(request: QueryRequest):
    """
    اطرح سؤالاً على المساعد الذكي.
    - **question**: السؤال الذي تريد طرحه.
    - **tenant_id**: معرّف النظام الذي تريد البحث فيه.
    """
    if not retriever:
        raise HTTPException(status_code=500, detail="المسترجع غير جاهز. يرجى مراجعة السجلات.")
    
    logger.info(f"🔍 استلام سؤال جديد للنظام '{request.tenant_id}': '{request.question}'")

    try:
        # --- هنا يحدث السحر: البحث في قاعدة البيانات ---
        # سنقوم بتصفية النتائج بناءً على tenant_id
        # ملاحظة: ChromaDB لا تدعم التصفية المتقدمة مباشرة في `get_relevant_documents` بهذه الطريقة
        # الطريقة الصحيحة هي استخدام `retriever.vectorstore.as_retriever` مع مرشح
        
        # إنشاء مسترجع مخصص لهذه الجلسة مع مرشح
        session_retriever = retriever.vectorstore.as_retriever(
            search_kwargs={
                'k': 5,
                'filter': {'tenant_id': request.tenant_id}
            }
        )
        
        # جلب المستندات ذات الصلة فقط لهذا النظام
        docs = session_retriever.get_relevant_documents(request.question)

        if not docs:
            logger.warning("لم يتم العثور على مستندات ذات صلة.")
            return [{"content": "لم أجد معلومات ذات صلة في قاعدة المعرفة لهذا النظام.", "metadata": {}}]

        logger.info(f"✅ تم العثور على {len(docs)} مستندات ذات صلة.")

        # تحويل المستندات إلى التنسيق المطلوب للاستجابة
        response_docs = []
        for doc in docs:
            # المحتوى الأصلي مخزن في مخزن المستندات، لكن المسترجع يجب أن يعيده
            # في هذه الحالة، المسترجع يعيد القطع المثرية، وهو ما نريده
            response_docs.append(
                DocumentResponse(content=doc.page_content, metadata=doc.metadata)
            )
        
        return response_docs

    except Exception as e:
        logger.error(f"❌ حدث خطأ أثناء معالجة السؤال: {e}")
        raise HTTPException(status_code=500, detail=f"خطأ داخلي في الخادم: {e}")

@app.get("/")
def read_root():
    return {"message": "مرحباً بك في واجهة برمجة تطبيقات المساعد الذكي!"}
