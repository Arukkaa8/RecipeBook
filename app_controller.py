"""Жизненный цикл: экран входа → проверенный сеанс → личная база → выход."""
from accounts import AccountStore
from mail_service import MailConfig,MailError
from credential_store import CredentialStore
from auth_ui import AuthWindow
import database as db
import sqlite3

class AppController:
    def __init__(self,store=None,template=None,mail_config=None):
        self.store=store or AccountStore();self.template=template
        self.credentials=CredentialStore(self.store.root)
        self.recovery_mail_config=mail_config or MailConfig.from_env() or self.credentials.load()
        self.mail_config=self.recovery_mail_config
        self.auth=None;self.main=None;self.session=None
    def start(self):
        self.auth=AuthWindow(self);self.auth.show()
    def open_book(self,session):
        from main import MainWindow
        user=self.store.user(session)
        try:
            self.session=session
            self.mail_config=self.recovery_mail_config
            if user["role"]=="admin":
                from admin_window import AdminWindow
                db.deactivate_account();self.main=AdminWindow(self,session)
            else:
                db.activate_account(self.store.root,user["id"],self.template)
                self.main=MainWindow(self,session)
                db.log_operation("Вход","Успешная авторизация")
            self.main.show()
            if self.auth:
                self.auth.hide();self.auth.deleteLater();self.auth=None
        except Exception:
            self.store.logout(session);self.session=None;db.deactivate_account();raise
    def logout(self):
        if self.main and self.main.busy():return
        if self.main and hasattr(self.main,"stack"):
            current=self.main.stack.currentWidget()
            if hasattr(current,"query_timer"):current.query_timer.stop()
        if self.session:
            try:
                if db.ACTIVE_USER:db.log_operation("Выход","Сеанс завершён")
            except sqlite3.Error:pass
            finally:self.store.logout(self.session)
        self.session=None
        window=self.main;self.main=None
        db.deactivate_account()
        self.start()
        if window:
            if hasattr(window,"cook_timer"):window.cook_timer.set_seconds(0)
            window.hide();window.deleteLater()
        self.mail_config=self.recovery_mail_config
    def finish(self):
        if self.session:
            try:
                if db.ACTIVE_USER:db.log_operation("Выход","Приложение закрыто")
            except sqlite3.Error:pass
            finally:self.store.logout(self.session)
        self.session=None;db.deactivate_account()


    def configure_recovery(self,session,config):
        self.store.require_admin(session)
        config.validate()
        self.recovery_mail_config=config;self.mail_config=config
        persisted=True
        try:self.credentials.save(config)
        except MailError:persisted=False
        self.store.audit_admin(session,"Настроена почта восстановления")
        return persisted
