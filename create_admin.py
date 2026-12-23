"""Создать первого администратора с локальной консоли владельца проекта."""
from accounts import AccountStore,AuthError
from getpass import getpass
import sys

def main():
    print("Щепотка — создание отдельного аккаунта администратора.")
    print("Используйте доступный вам адрес, отличный от обычного аккаунта.")
    try:
        name=input("Имя [Администратор]: ").strip() or "Администратор"
        email=input("Email администратора: ").strip()
        password=getpass("Новый пароль (от 8 символов): ")
        confirm=getpass("Подтверждение пароля: ")
        AccountStore().create_first_admin(name,email,password,confirm)
        print("Администратор создан. Запустите python main.py и войдите с его почтой и паролем.")
        return 0
    except (AuthError,KeyboardInterrupt,EOFError) as e:
        print("Не удалось создать:",e);return 1
if __name__=="__main__":sys.exit(main())
