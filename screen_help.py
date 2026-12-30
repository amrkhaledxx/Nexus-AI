"""Explicit, single-crop questions. Content inside a screenshot has no action channel."""
import re
from conversation import SCREEN,words
TASKS={
    "Explain":"Explain the visible page clearly. Point out uncertainty.",
    "Locate a button":"Name the relevant control and describe its position relative to visible labels. Do not claim a click.",
    "Read and solve":"Read the visible question and explain the solution step by step. Flag any unreadable text.",
    "Troubleshoot":"Transcribe the visible error, explain its likely cause and propose a safe fix for review.",
    "Settings":"Identify the visible settings and explain exactly which control to change and why."
}
def screen_task(text):
    n=words(text)
    if n in SCREEN:
        return "Troubleshoot" if re.search(r"error|خطا",n) else "Explain"
    if re.search(r"[\r\n<>;|\"“”]",text):return
    patterns={
        "Troubleshoot":r"(?:(?:شايف|حل|صلح|اشرحلي|اشرح) (?:الايرور|الارور|الخطا)(?: اللي)? (?:قدامي|علي الشاش[هة])(?:[ ،.؟]+صلحه)?|(?:fix|explain|diagnose) (?:this|the) error(?: on (?:my|the) screen)?)",
        "Explain":r"(?:اشرح(?:لي| لي)? الصفح[هة] (?:اللي فاتحها|دي|اللي قدامي)|explain (?:this|the current) page)",
        "Locate a button":r"(?:فين (?:الزرار|الزر|زر) .+|where (?:is|do i find) .+ (?:button|on (?:my|this) screen)|where (?:should|do) i click(?: .+)?)",
        "Read and solve":r"(?:اقرا (?:السؤال|المساله|المسالة) (?:ده|دي)(?: و?فهم(?:ه|ها)ولي| و?حل(?:ه|ها))?|(?:read|solve|explain) this (?:problem|question)(?: on my screen)?)",
        "Settings":r"(?:ساعدني (?:اظبط|اضبط) (?:اعدادات|الاعدادات)(?: .+)?|help me (?:configure|adjust|set up) (?:this|the) (?:app|program|settings)(?: .+)?)"
    }
    return next((k for k,p in patterns.items() if re.fullmatch(p,n)),None)
