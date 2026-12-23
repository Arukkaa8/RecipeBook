"""Настройки SMTP сохраняются в системном хранилище, а не в SQLite/JSON."""
from pathlib import Path
from dataclasses import asdict
import sys,hashlib,json
from mail_service import MailConfig,MailError

class CredentialStore:
    def __init__(self,root,backend=None):
        path=str(Path(root).resolve()).casefold() if sys.platform=="win32" else str(Path(root).resolve())
        self.service="Shchepotka SMTP "+hashlib.sha256(path.encode("utf-8")).hexdigest()[:24]
        self.backend=backend
    def _backend(self):
        if self.backend is not None:return self.backend
        # Исключаем сторонние plaintext/backends. На Windows — WinVault.
        if sys.platform!="win32":raise MailError("Постоянное хранение SMTP доступно в Windows. На этой ОС настройки действуют до закрытия.")
        try:
            from keyring.backends.Windows import WinVaultKeyring
            return WinVaultKeyring()
        except Exception as e:raise MailError("Не удалось подключить диспетчер учётных данных Windows. Установите зависимости.") from e
    def load(self):
        try:
            raw=self._backend().get_password(self.service,"recovery")
            return MailConfig(**json.loads(raw)).validate() if raw else None
        except Exception:return None
    def save(self,config):
        config.validate()
        try:self._backend().set_password(self.service,"recovery",json.dumps(asdict(config),ensure_ascii=False))
        except Exception as e:raise MailError("Не удалось сохранить SMTP в защищённом хранилище Windows. Настройки будут действовать только до закрытия.") from e
    def clear(self):
        try:
            b=self._backend()
            if b.get_password(self.service,"recovery"):b.delete_password(self.service,"recovery")
        except Exception as e:raise MailError("Не удалось удалить настройки из системного хранилища.") from e
