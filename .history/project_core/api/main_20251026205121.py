# project_core/api/main.py

import logging
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any

# --- استيراد الوحدات المخصصة ---
# نستورد المسترجع (retriever) الذي تم تهيئته مسبقًا ليكون جاهزًا
from project_core.core.retrieval import retriever
# نستورد دالة تهيئة النموذج اللغوي الكبير
from project_core.core.config import get_generative_llm

# --- إعداد التطبيق والمسجل ---
app = FastAPI(
    title="API المساعد الذكي متعدد الأنظمة",
    description="واجهة برمجة تطبيقات للتحدث مع المساعد الذكي القادر على فهم المستندات العربية.",
    version="1.0.0",
)
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(name)s - %(message)s')
logger = logging.getLogger(__name__)

# --- نماذج البيانات للطلبات والاستجابات (Pydantic Models) ---
class QueryRequest(BaseModel):
    question: str
    tenant_id: str

class DocumentResponse(BaseModel):
    content: str
    metadata: Dict[str, Any]

# --- تهيئة النموذج اللغوي الكبير عند بدء التشغيل ---
try:
    # سيتم تنزيل هذا النموذج عند أول تشغيل إذا لم يكن موجودًا
    generative_llm = get_generative_llm()
    logger.info("✅ تم تهيئة النموذج اللغوي الكبير (LLM) بنجاح وجاهز لتوليد الإجابات.")
except Exception as e:
    logger.error(f"❌ فشل فادح في تهيئة النموذج اللغوي الكبير: {e}")
    generative_llm = None

# --- نقطة النهاية الرئيسية للاستعلام (The Main Endpoint) ---
@app.post("/ask", response_model=List[DocumentResponse], summary="اطرح سؤالاً على المساعد")
async def ask_assistant(request: QueryRequest):
    """
    اطرح سؤالاً على المساعد الذكي واحصل على المستندات ذات الصلة.

    - **question**: السؤال الذي تريد طرحه باللغة العربية.
    - **tenant_id**: معرّف النظام (العميل) الذي تريد البحث في قاعدة معارفه.
    """
    if not retriever:
        raise HTTPException(status_code=500, detail="المسترجع (Retriever) غير جاهز. يرجى مراجعة سجلات الخادم.")
    
    logger.info(f"🔍 استلام سؤال جديد للنظام '{request.tenant_id}': '{request.question}'")

    try:
        # --- **هنا يحدث السحر: البحث مع التصفية النشطة** ---
        # نقوم بإنشاء مسترجع مخصص لهذه الجلسة مع مرشح tenant_id
        # هذا يضمن عزل البيانات بشكل كامل بين الأنظمة
        logger.info(f"--- تطبيق مرشح البحث: سيتم البحث فقط في مستندات النظام '{request.tenant_id}' ---")
        session_retriever = retriever.vectorstore.as_retriever(
            search_kwargs={
                'k': 5,  # جلب أفضل 5 نتائج متطابقة
                'filter': {'tenant_id': request.tenant_id}
            }
        )
        
        # جلب المستندات ذات الصلة فقط لهذا النظام المحدد
        docs = session_retriever.get_relevant_documents(request.question)

        if not docs:
            logger.warning(f"⚠️ لم يتم العثور على مستندات ذات صلة للسؤال في قاعدة معارف النظام '{request.tenant_id}'.")
            # إرجاع استجابة واضحة للمستخدم
            return [DocumentResponse(content="لم أجد معلومات ذات صلة بسؤالك في قاعدة المعرفة المخصصة لهذا النظام.", metadata={"tenant_id": request.tenant_id, "status": "not_found"})]

        logger.info(f"✅ تم العثور على {len(docs)} مستندات ذات صلة من النظام '{request.tenant_id}'.")

        # تحويل المستندات التي تم العثور عليها إلى تنسيق الاستجابة المطلوب
        response_docs = []
        for doc in docs:
            response_docs.append(
                DocumentResponse(content=doc.page_content, metadata=doc.metadata)
            )
        
        return response_docs

    except Exception as e:
        # تسجيل الخطأ بالتفصيل للمساعدة في تصحيحه
        logger.error(f"❌ حدث خطأ فادح أثناء معالجة السؤال: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"خطأ داخلي في الخادم أثناء معالجة الطلب. التفاصيل: {e}")

@app.get("/", summary="نقطة التحقق من الحالة")
def read_root():
    """
    نقطة نهاية بسيطة للتحقق من أن الخادم يعمل.
    """
    return {"message": "مرحباً بك في واجهة برمجة تطبيقات المساعد الذكي! الخادم يعمل بشكل صحيح."}
