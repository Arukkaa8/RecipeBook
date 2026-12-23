"""Запуск с доверенным почтовым сервисом: настройки вводятся локально, не в чате."""
from getpass import getpass
from mail_service import MailConfig
from main import launch
import sys

def main():
    print("Щепотка — запуск с почтой восстановления и отчётов")
    print("Используйте выделенный почтовый ящик проекта и параметры вашего провайдера.")
    print("Пароль вводится скрыто, хранится в памяти до завершения приложения.")
    try:
        host=input("SMTP-сервер: ").strip()
        security=(input("Защита SSL/STARTTLS [SSL]: ").strip() or "SSL").upper()
        port=int(input("Порт [465 для SSL / 587 для STARTTLS]: ").strip() or (465 if security=="SSL" else 587))
        username=input("SMTP-логин: ").strip()
        sender=input("Email отправителя [SMTP-логин]: ").strip() or username
        password=getpass("SMTP-пароль приложения: ")
        config=MailConfig(host,port,security,username,password,sender).validate()
        print("Настройки приняты. Сервер будет проверен при отправке.")
        return launch(config)
    except (ValueError,KeyboardInterrupt,EOFError) as exc:
        print("Запуск отменён или параметры не подходят:",exc)
        return 1

if __name__=="__main__":sys.exit(main())
