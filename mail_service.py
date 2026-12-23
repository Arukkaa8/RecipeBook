"""SMTP через SSL или STARTTLS. Нет встроенных паролей, нет фиктивной отправки."""
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
import os,re,ssl,smtplib
from accounts import normalize_email

class MailError(ValueError):pass

@dataclass(frozen=True)
class MailConfig:
    host:str
    port:int
    security:str
    username:str
    password:str
    sender:str
    def validate(self):
        if not self.host or not re.fullmatch(r"[A-Za-z0-9.-]+",self.host) or not 1<=self.port<=65535:
            raise MailError("Укажите SMTP-сервер и порт.")
        if self.security not in ("SSL","STARTTLS"):raise MailError("Выберите TLS-защиту.")
        if not self.username or not self.password:raise MailError("Укажите SMTP-логин и пароль приложения.")
        normalize_email(self.sender)
        return self
    @classmethod
    def from_env(cls):
        if not os.environ.get("RECIPE_SMTP_HOST"):return None
        try:return cls(os.environ["RECIPE_SMTP_HOST"].strip(),int(os.environ.get("RECIPE_SMTP_PORT","465")),
            os.environ.get("RECIPE_SMTP_SECURITY","SSL").upper(),os.environ.get("RECIPE_SMTP_USER",""),
            os.environ.get("RECIPE_SMTP_PASSWORD",""),os.environ.get("RECIPE_SMTP_SENDER",os.environ.get("RECIPE_SMTP_USER",""))).validate()
        except Exception:return None

def send_mail(config,recipient,subject,body,attachment=None,filename=None,mime="application/pdf"):
    if not config:raise MailError("Сначала настройте SMTP-почту.")
    config.validate();recipient=normalize_email(recipient)
    msg=EmailMessage();msg["From"]=normalize_email(config.sender);msg["To"]=recipient;msg["Subject"]=subject;msg.set_content(body)
    if attachment is not None:
        major,minor=mime.split("/",1)
        msg.add_attachment(attachment,maintype=major,subtype=minor,filename=filename or "report.pdf")
    context=ssl.create_default_context()
    try:
        if config.security=="SSL":
            with smtplib.SMTP_SSL(config.host,config.port,context=context,timeout=15) as smtp:
                smtp.login(config.username,config.password);refused=smtp.send_message(msg)
        else:
            with smtplib.SMTP(config.host,config.port,timeout=15) as smtp:
                smtp.ehlo();smtp.starttls(context=context);smtp.ehlo()
                smtp.login(config.username,config.password);refused=smtp.send_message(msg)
        if refused:raise MailError("Почтовый сервер отклонил получателя.")
    except smtplib.SMTPAuthenticationError as e:raise MailError("SMTP: ошибка авторизации. Проверьте логин и пароль приложения.") from e
    except (smtplib.SMTPException,OSError,ssl.SSLError) as e:raise MailError("Не удалось отправить письмо. Проверьте сервер, порт, TLS и интернет.") from e

def send_recovery(config,email,code):
    send_mail(config,email,"Щепотка — код восстановления",f"Код подтверждения: {code}\nКод действует 10 минут. Если вы не запрашивали смену пароля, проигнорируйте письмо.")


def send_registration(config,email,code):
    send_mail(config,email,"Щепотка — подтверждение регистрации",
              f"Для создания аккаунта в приложении «Щепотка» введите код: {code}\n"
              "Код действует 10 минут. Если вы не запрашивали регистрацию, проигнорируйте письмо.")
