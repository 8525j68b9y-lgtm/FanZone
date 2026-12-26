import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER)


def send_code(email: str, code: str):
    """Отправляет код на email. Если SMTP не настроен — печатает в консоль."""
    if not SMTP_HOST or not SMTP_USER:
        print(f"\n[DEV] Код подтверждения для {email}: {code}\n")
        return

    msg = MIMEMultipart()
    msg["From"] = SMTP_FROM
    msg["To"] = email
    msg["Subject"] = "FanZone — код подтверждения"
    body = (
        f"Здравствуйте!\n\n"
        f"Ваш код подтверждения: {code}\n\n"
        f"Код действует 10 минут.\n"
        f"Если вы не регистрировались на FanZone — просто проигнорируйте письмо."
    )
    msg.attach(MIMEText(body, "plain", "utf-8"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.send_message(msg)
        print(f"[MAIL] Код отправлен на {email}")
    except Exception as e:
        print(f"[MAIL ERROR] {e}")
        print(f"[DEV] Код подтверждения для {email}: {code}")