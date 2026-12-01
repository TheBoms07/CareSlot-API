import os
import smtplib

from dotenv import load_dotenv
from email.message import EmailMessage


load_dotenv()


def send_email(to_email: str, subject: str, body: str):
    smtp_email = os.getenv("SMTP_EMAIL")
    smtp_password = os.getenv("SMTP_PASSWORD")
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))

    if not smtp_email or not smtp_password:
        raise ValueError("SMTP email credentials are missing.")

    message = EmailMessage()
    message["Subject"] = subject

    # Display CareSlot as the sender name
    message["From"] = f"CareSlot <{smtp_email}>"

    message["To"] = to_email
    message.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_email, smtp_password)
        server.send_message(message)


def send_verification_email(to_email: str, verification_link: str):
    subject = "Verify your CareSlot email address"

    body = f"""
Hello,

Thank you for registering with CareSlot.

Please click the link below to verify your email address:

{verification_link}

This verification link will expire after 30 minutes.

If you did not create a CareSlot account, you can ignore this email.

Thank you,
CareSlot Team
"""

    send_email(
        to_email=to_email,
        subject=subject,
        body=body
    )