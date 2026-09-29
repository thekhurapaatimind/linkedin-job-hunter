from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, OPENAI_API_KEY
from evaluator import evaluate_job
from notifier import send_job_alert

print("1. Testing LLM connection...")
sample_eval = evaluate_job(
    candidate_profile="Python Backend Engineer with 2 years experience in FastAPI, PostgreSQL, Redis.",
    title="Junior Python Engineer",
    company="Acme Corp",
    description="Looking for a Python developer proficient in building REST APIs and writing SQL."
)
print("-> LLM Response Received:")
print(f"   Score: {sample_eval.get('score')}/100")
print(f"   Verdict: {sample_eval.get('verdict')}")

print("\n2. Testing Telegram notification...")
sample_job = {
    "title": "Backend Software Engineer (Test)",
    "company": "Test Labs",
    "location": "Bengaluru, India",
    "apply_url": "https://www.linkedin.com"
}
send_job_alert(sample_job, sample_eval)
print("-> Notification dispatched! Check your Telegram chat.")