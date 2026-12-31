from app import app, mail
from flask_mail import Message

with app.app_context():
    msg = Message(
        subject="SCMS Email Test",
        recipients=[app.config["MAIL_USERNAME"]],
        body="SCMS Email Test Successful!"
    )

    mail.send(msg)

    print("Email sent successfully!")