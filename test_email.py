from app.utils.email import send_email

send_email(
    to_email="YOUR_GMAIL_ADDRESS@gmail.com",
    subject="CareSlot Email Test",
    body="Congratulations! Your CareSlot API can now send emails successfully."
)

print("Test email sent successfully!")