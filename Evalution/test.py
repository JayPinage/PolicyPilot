from app.Rag.guardrails import detect_and_redact_pii


print(detect_and_redact_pii(
    "My PAN is ABCDE1234F"
))

print(detect_and_redact_pii(
    "My Aadhaar number is 2345 6789 1234"
))

print(detect_and_redact_pii(
    "My name is Rahul Sharma"
))