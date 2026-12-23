"""Экраны входа, регистрации, восстановления и настройки SMTP."""
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QFrame,QLineEdit,
    QStackedWidget,QDialog,QSpinBox,QCheckBox,QMessageBox,QSizePolicy)
from PySide6.QtCore import Qt,QThread,Signal,QObject
from PySide6.QtGui import QPixmap
from accounts import AuthError,normalize_email
from mail_service import MailConfig,send_recovery,send_registration,MailError
from ui import label,button,panel,row,combo
from visuals import theme_style,glyph
from pan_animation import PanAnimation

class MailJob(QThread):
    result=Signal(bool,str)
    def __init__(self,fn,parent=None):super().__init__(parent);self.fn=fn
    def run(self):
        try:self.fn();self.result.emit(True,"")
        except Exception as e:self.result.emit(False,str(e))

def run_job(owner,fn,done):
    """Выполнение SMTP в рабочем потоке. Не оставляет незавершённый QThread."""
    job=MailJob(fn,owner);owner._mail_job=job
    job.result.connect(done)
    def cleanup():
        if getattr(owner,"_mail_job",None) is job:owner._mail_job=None
        job.deleteLater()
    job.finished.connect(cleanup);job.start()
    return job

class SmtpDialog(QDialog):
    def __init__(self,controller,parent=None):
        super().__init__(parent);self.controller=controller;self.setWindowTitle("Настройка почты");self.resize(520,460)
        l=QVBoxLayout(self);l.setContentsMargins(24,22,24,22);l.addWidget(label("Подключение SMTP","section"))
        l.addWidget(label("Используйте выделенный почтовый ящик проекта и пароль приложения, выданный сервисом. Настройки хранятся только в памяти до закрытия программы.","muted",True))
        c=controller.mail_config
        self.host=QLineEdit(c.host if c else "");self.host.setPlaceholderText("SMTP-сервер вашего провайдера")
        self.port=QSpinBox();self.port.setRange(1,65535);self.port.setValue(c.port if c else 465)
        self.security=combo(["SSL","STARTTLS"],c.security if c else "SSL")
        self.security.currentTextChanged.connect(lambda v:self.port.setValue(465 if v=="SSL" else 587))
        self.user=QLineEdit(c.username if c else "");self.sender=QLineEdit(c.sender if c else "")
        self.password=QLineEdit();self.password.setEchoMode(QLineEdit.EchoMode.Password);self.password.setPlaceholderText("Пароль приложения (не пароль аккаунта Щепотки)")
        for name,field in [("Сервер",self.host),("Порт",self.port),("Защита",self.security),("SMTP-логин",self.user),("Email отправителя",self.sender),("Пароль SMTP",self.password)]:
            l.addWidget(label(name));l.addWidget(field)
        rr=row();rr.addWidget(button("Отмена",self.reject));rr.addWidget(button("Сохранить настройки",self.save,"primary"));l.addLayout(rr)
    def save(self):
        prev=self.controller.mail_config
        secret=self.password.text()
        if not secret and prev and prev.username==self.user.text().strip() and prev.host==self.host.text().strip():secret=prev.password
        try:
            cfg=MailConfig(self.host.text().strip(),self.port.value(),self.security.currentText(),self.user.text().strip(),secret,self.sender.text().strip()).validate()
            self.controller.mail_config=cfg;self.accept()
        except Exception as e:QMessageBox.warning(self,"Проверьте настройки",str(e))

def password_field(placeholder=""):
    p=QLineEdit();p.setEchoMode(QLineEdit.EchoMode.Password);p.setPlaceholderText(placeholder);p.setMaxLength(128);return p

class AuthWindow(QMainWindow):
    def __init__(self,controller):
        super().__init__();self.controller=controller;self.store=controller.store;self._mail_job=None
        self.setWindowTitle("Щепотка — вход в аккаунт");self.resize(1040,720);self.setMinimumSize(760,560);self.setStyleSheet(theme_style(False))
        central=QWidget();central.setObjectName("page");self.setCentralWidget(central)
        outer=QHBoxLayout(central);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        left=QFrame();left.setObjectName("sidebar");left.setMinimumWidth(290);left.setMaximumWidth(410)
        l=QVBoxLayout(left);l.setContentsMargins(28,34,28,26);l.setSpacing(18);brand=row()
        icon=label();icon.setPixmap(glyph("leaf").pixmap(36,36));brand.addWidget(icon);brand.addWidget(label("Щепотка","logo"),1);l.addLayout(brand)
        l.addWidget(label("ЛИЧНАЯ КНИГА РЕЦЕПТОВ","tiny"))
        l.addStretch(1)
        l.addWidget(PanAnimation())
        l.addWidget(label("Любимые вкусы — в одном месте","heading",True))
        l.addWidget(label("Храните свою коллекцию, планируйте блюда и находите рецепты из имеющихся продуктов.","muted",True))
        l.addStretch(1);outer.addWidget(left,4)
        right=QWidget();r=QVBoxLayout(right);r.setContentsMargins(40,24,40,24)
        r.addStretch(1);self.stack=QStackedWidget();r.addWidget(self.stack);r.addStretch(1)
        outer.addWidget(right,6)
        self.login_page=self.make_login();self.register_page=self.make_register();self.reset_page=self.make_reset()
        for p in [self.login_page,self.register_page,self.reset_page]:self.stack.addWidget(p)
        self.view("login")
    def form(self,title,sub):
        w=QWidget();l=QVBoxLayout(w);l.setContentsMargins(0,0,0,0);l.setSpacing(10)
        l.addWidget(label(title,"heading",True));l.addWidget(label(sub,"muted",True))
        return w,l
    def make_login(self):
        w,l=self.form("С возвращением","Войдите, чтобы открыть свою книгу рецептов.")
        self.login_email=QLineEdit();self.login_email.setPlaceholderText("name@example.com")
        self.login_pass=password_field("Ваш пароль")
        l.addWidget(label("Электронная почта"));l.addWidget(self.login_email);l.addWidget(label("Пароль"));l.addWidget(self.login_pass)
        self.login_msg=label("","dangerText",True);l.addWidget(self.login_msg)
        self.login_btn=button("Войти",self.login,"primary");l.addWidget(self.login_btn)
        self.login_pass.returnPressed.connect(self.login);self.login_email.returnPressed.connect(lambda:self.login_pass.setFocus())
        rr=row();rr.addWidget(button("Забыли пароль?",lambda:self.view("reset"),"flat"));rr.addStretch();rr.addWidget(button("Создать аккаунт",lambda:self.view("register")));l.addLayout(rr)
        return w
    def make_register(self):
        w,l=self.form("Создать аккаунт","Подтвердите электронную почту кодом из письма.")
        self.reg_name=QLineEdit();self.reg_name.setPlaceholderText("Ваше имя");self.reg_name.setMaxLength(80)
        self.reg_email=QLineEdit();self.reg_email.setPlaceholderText("name@example.com")
        self.reg_code=QLineEdit();self.reg_code.setPlaceholderText("8 цифр из письма");self.reg_code.setMaxLength(8)
        self.reg_pass=password_field("Не менее 8 символов");self.reg_confirm=password_field("Повторите пароль")
        l.addWidget(label("Имя"));l.addWidget(self.reg_name)
        l.addWidget(label("Электронная почта"));l.addWidget(self.reg_email)
        l.addWidget(label("Код подтверждения"))
        rr=row();rr.addWidget(self.reg_code,1)
        self.reg_send=button("Получить код",self.request_registration);rr.addWidget(self.reg_send);l.addLayout(rr)
        for n,f in [("Пароль",self.reg_pass),("Подтверждение пароля",self.reg_confirm)]:l.addWidget(label(n));l.addWidget(f)
        self.reg_msg=label("","muted",True);l.addWidget(self.reg_msg)
        l.addWidget(label("Администратор видит имя, email, время и тип действий, но не пароли, коды или содержимое личных запросов.","muted",True))
        self.reg_submit=button("Зарегистрироваться",self.register,"primary");l.addWidget(self.reg_submit)
        l.addWidget(button("← Уже есть аккаунт",lambda:self.view("login"),"flat"))
        self.reg_email.textChanged.connect(self.registration_email_changed)
        return w
    def registration_email_changed(self):
        self.reg_code.clear();self.reg_msg.clear()
    def request_registration(self):
        if self._mail_job and self._mail_job.isRunning():return
        try:
            email=normalize_email(self.reg_email.text())
            config=self.controller.recovery_mail_config
            if not config:raise MailError("Почта ещё не подключена администратором.")
            config.validate()
        except Exception as e:self.reg_msg.setText(str(e));return
        self.reg_email.setEnabled(False);self.reg_send.setEnabled(False);self.reg_submit.setEnabled(False)
        self.reg_code.clear();self.reg_msg.setText("Отправляем код…")
        def done(ok,err):
            self.reg_email.setEnabled(True);self.reg_send.setEnabled(True);self.reg_submit.setEnabled(True)
            self.reg_msg.setText("Письмо отправлено. Проверьте входящие и спам. Код действует 10 минут." if ok else err)
            if ok:self.reg_code.setFocus()
        run_job(self,lambda:self.store.request_registration(email,lambda e,c:send_registration(config,e,c)),done)
    def make_reset(self):
        w,l=self.form("Восстановить пароль","Получите письмо с одноразовым кодом на почту аккаунта.")
        self.reset_email=QLineEdit();self.reset_email.setPlaceholderText("name@example.com")
        l.addWidget(label("Электронная почта"));l.addWidget(self.reset_email)
        self.send_btn=button("Отправить код на почту",self.request_code);l.addWidget(self.send_btn)
        self.code=QLineEdit();self.code.setPlaceholderText("8 цифр");self.code.setMaxLength(8)
        self.new_pass=password_field("Не менее 8 символов");self.confirm=password_field("Повторите новый пароль")
        for n,f in [("Код подтверждения",self.code),("Новый пароль",self.new_pass),("Подтверждение",self.confirm)]:l.addWidget(label(n));l.addWidget(f)
        self.reset_msg=label("","muted",True);l.addWidget(self.reset_msg)
        self.reset_btn=button("Сменить пароль",self.reset,"primary");l.addWidget(self.reset_btn)
        l.addWidget(button("← Вернуться ко входу",lambda:self.view("login"),"flat"));return w
    def view(self,name):
        if self._mail_job and self._mail_job.isRunning():return
        pages={"login":self.login_page,"register":self.register_page,"reset":self.reset_page};self.stack.setCurrentWidget(pages[name])
        self.login_msg.clear();self.reg_msg.clear();self.reset_msg.clear()
        if name=="register" and not self.controller.recovery_mail_config:self.reg_msg.setText("Регистрация станет доступна, когда администратор подключит почту.")
        if name=="reset":self.reset_email.setText(self.login_email.text());self.reset_msg.setText("Код действует 10 минут." if self.controller.recovery_mail_config else "Почта пока не подключена администратором.")
    def login(self):
        try:
            session=self.store.login(self.login_email.text(),self.login_pass.text())
            self.login_pass.clear();self.controller.open_book(session)
        except Exception as e:self.login_msg.setText(str(e))
    def register(self):
        if self._mail_job and self._mail_job.isRunning():return
        try:
            self.store.register(self.reg_name.text(),self.reg_email.text(),self.reg_pass.text(),self.reg_confirm.text(),self.reg_code.text())
            self.login_email.setText(self.reg_email.text());self.reg_pass.clear();self.reg_confirm.clear();self.reg_code.clear();self.view("login")
            QMessageBox.information(self,"Аккаунт создан","Войдите с зарегистрированной почтой и паролем.")
        except Exception as e:self.reg_msg.setText(str(e))
    def request_code(self):
        try:
            email=normalize_email(self.reset_email.text())
            if not self.controller.recovery_mail_config:raise MailError("Почта восстановления ещё не подключена администратором.")
            self.controller.recovery_mail_config.validate()
        except Exception as e:self.reset_msg.setText(str(e));return
        config=self.controller.recovery_mail_config; self.send_btn.setEnabled(False); self.reset_btn.setEnabled(False);self.reset_msg.setText("Отправка запроса…")
        def done(ok,err):
            self.send_btn.setEnabled(True);self.reset_btn.setEnabled(True)
            self.reset_msg.setText("Если аккаунт зарегистрирован, код отправлен. Проверьте входящие и спам. Код действителен 10 минут." if ok else err)
        run_job(self,lambda:self.store.request_reset(email,lambda e,c:send_recovery(config,e,c)),done)
    def reset(self):
        try:
            self.store.reset_password(self.reset_email.text(),self.code.text(),self.new_pass.text(),self.confirm.text())
            self.login_email.setText(self.reset_email.text());self.code.clear();self.new_pass.clear();self.confirm.clear();self.view("login")
            QMessageBox.information(self,"Пароль изменён","Войдите с новым паролем.")
        except Exception as e:self.reset_msg.setText(str(e))
    def closeEvent(self,event):
        if self._mail_job and self._mail_job.isRunning():
            QMessageBox.information(self,"Отправка","Подождите завершения отправки.");event.ignore();return
        super().closeEvent(event)
