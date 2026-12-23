"""Временные сеансы для автотестов."""
from pathlib import Path
from accounts import AccountStore
from app_controller import AppController

def verified_register(store,name,email,password,confirmation):
    """Тестовая доставка кода (сетевые письма не отправляются)."""
    codes=[]
    store.request_registration(email,lambda _,code:codes.append(code))
    return store.register(name,email,password,confirmation,codes[0])

def authorized_window(root,template):
    store=AccountStore(Path(root)/"account_test")
    verified_register(store,"Тестовый пользователь","test@example.com","Test1234","Test1234")
    controller=AppController(store,template)
    controller.open_book(store.login("test@example.com","Test1234"))
    return controller.main
