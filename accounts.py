"""Учётные записи, хэширование паролей, короткоживущие сеансы и восстановление."""
from pathlib import Path
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib,hmac,sqlite3,secrets,time,re
import uuid
import threading

BASE_DIR=Path(__file__).resolve().parent
DEFAULT_ROOT=BASE_DIR/"data"
ITERATIONS=600_000
MIN_PASSWORD=8
MAX_PASSWORD=128
EMAIL_RE=re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}$")

class AuthError(ValueError):pass

def normalize_email(email):
    value=email.strip().casefold()
    if len(value)>254 or not EMAIL_RE.fullmatch(value) or ".." in value or value.startswith(".") or ".@" in value:
        raise AuthError("Введите корректный адрес электронной почты.")
    return value

def valid_password(password):
    if not MIN_PASSWORD<=len(password)<=MAX_PASSWORD or not password.strip():
        raise AuthError(f"Пароль должен содержать от {MIN_PASSWORD} до {MAX_PASSWORD} символов.")
    return password

def hash_secret(value,salt=None,iterations=ITERATIONS):
    salt=salt or secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",value.encode("utf-8"),salt,iterations)
    return salt.hex(),digest.hex()

def verify_secret(value,salt,digest,iterations=ITERATIONS):
    if len(value)>MAX_PASSWORD:return False
    try:return hmac.compare_digest(hash_secret(value,bytes.fromhex(salt),iterations)[1],digest)
    except (ValueError,TypeError):return False

@dataclass(frozen=True)
class Session:
    user_id:str
    token:str

class AccountStore:
    def __init__(self,root=DEFAULT_ROOT):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/"accounts.db";self.active={};self.lock=threading.RLock()
        with self.db() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS users(
              id TEXT PRIMARY KEY, name TEXT NOT NULL,email TEXT NOT NULL UNIQUE COLLATE NOCASE,
              salt TEXT NOT NULL,password_hash TEXT NOT NULL,iterations INTEGER NOT NULL,
              bio TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
              CREATE TABLE IF NOT EXISTS reset_codes(
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                salt TEXT NOT NULL,code_hash TEXT NOT NULL,expires_at REAL NOT NULL, attempts INTEGER NOT NULL,
                sent_at REAL NOT NULL);
              CREATE TABLE IF NOT EXISTS login_limits(
                email TEXT PRIMARY KEY,failures INTEGER NOT NULL,blocked_until REAL NOT NULL);
              CREATE TABLE IF NOT EXISTS recovery_limits(
                email TEXT PRIMARY KEY,last_request REAL NOT NULL);
              CREATE TABLE IF NOT EXISTS registration_codes(
                email TEXT PRIMARY KEY, salt TEXT NOT NULL, code_hash TEXT NOT NULL,
                expires_at REAL NOT NULL, attempts INTEGER NOT NULL, sent_at REAL NOT NULL,
                delivered INTEGER NOT NULL DEFAULT 0 CHECK(delivered IN (0,1)));
              CREATE TABLE IF NOT EXISTS registration_requests(
                id INTEGER PRIMARY KEY, requested_at REAL NOT NULL);
            """)
            if "role" not in {r[1] for r in c.execute("PRAGMA table_info(users)")}:
                c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','admin'))")
            c.execute("""CREATE TABLE IF NOT EXISTS account_audit(
                id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT NOT NULL REFERENCES users(id),
                event TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            c.execute("CREATE INDEX IF NOT EXISTS account_audit_user ON account_audit(user_id,id)")
        self.dummy_salt,self.dummy_hash=hash_secret(secrets.token_hex(24))
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON")
        try:
            with c:yield c
        finally:c.close()
    @staticmethod
    def safe(row):
        return {k:row[k] for k in ("id","name","email","bio","created_at","role")}
    def request_registration(self,email,send):
        """Отдельный код регистрации; выдаётся только на незанятый адрес."""
        email=normalize_email(email);now=time.time()
        code=f"{secrets.randbelow(100_000_000):08d}"
        salt,digest=hash_secret(code,iterations=150_000)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone():
                raise AuthError("Эта почта уже зарегистрирована.")
            last=c.execute("SELECT sent_at FROM registration_codes WHERE email=?",(email,)).fetchone()
            if last and now-last[0]<60:raise AuthError("Повторная отправка возможна через 60 секунд.")
            c.execute("DELETE FROM registration_requests WHERE requested_at<?",(now-3600,))
            if c.execute("SELECT COUNT(*) FROM registration_requests").fetchone()[0]>=20:
                raise AuthError("Слишком много запросов регистрации. Повторите позже.")
            c.execute("DELETE FROM registration_codes WHERE expires_at<? AND sent_at<?",(now,now-3600))
            c.execute("INSERT INTO registration_requests(requested_at) VALUES(?)",(now,))
            c.execute("""INSERT INTO registration_codes(email,salt,code_hash,expires_at,attempts,sent_at,delivered)
                VALUES(?,?,?,?,?,?,0) ON CONFLICT(email) DO UPDATE SET salt=excluded.salt,
                code_hash=excluded.code_hash,expires_at=excluded.expires_at,attempts=excluded.attempts,
                sent_at=excluded.sent_at,delivered=0""",(email,salt,digest,now+600,5,now))
        try:
            send(email,code)
        except Exception:
            with self.db() as c:
                c.execute("UPDATE registration_codes SET expires_at=0,delivered=0 WHERE email=? AND code_hash=?",(email,digest))
            raise
        with self.db() as c:
            result=c.execute("UPDATE registration_codes SET delivered=1,expires_at=? WHERE email=? AND code_hash=?",(time.time()+600,email,digest))
            if result.rowcount!=1:raise AuthError("Запрос устарел. Запросите новый код.")

    def register(self,name,email,password,confirmation,code=""):
        """Создаёт аккаунт только с действующим кодом для указанной почты."""
        name=name.strip();email=normalize_email(email);valid_password(password)
        if not name or len(name)>80:raise AuthError("Укажите имя (до 80 символов).")
        if password!=confirmation:raise AuthError("Пароли не совпадают.")
        code=code.strip()
        if not re.fullmatch(r"[0-9]{8}",code):raise AuthError("Введите 8 цифр из письма подтверждения.")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone():raise AuthError("Эта почта уже зарегистрирована.")
            row=c.execute("SELECT * FROM registration_codes WHERE email=?",(email,)).fetchone()
            if not row or not row["delivered"] or row["expires_at"]<=time.time() or row["attempts"]<=0:
                raise AuthError("Код недействителен или истёк. Запросите новый.")
            if not verify_secret(code,row["salt"],row["code_hash"],150_000):
                c.execute("UPDATE registration_codes SET attempts=attempts-1 WHERE email=?",(email,))
                c.commit()
                raise AuthError("Неверный код подтверждения.")
            salt,digest=hash_secret(password)
            uid=uuid.uuid4().hex
            try:c.execute("INSERT INTO users(id,name,email,salt,password_hash,iterations) VALUES(?,?,?,?,?,?)",(uid,name,email,salt,digest,ITERATIONS))
            except sqlite3.IntegrityError:raise AuthError("Эта почта уже зарегистрирована.")
            c.execute("DELETE FROM registration_codes WHERE email=?",(email,))
            self.add_audit(c,uid,"Регистрация")
            self.add_audit(c,uid,"Почта подтверждена")
        return uid
    def login(self,email,password):
        email=normalize_email(email)
        with self.db() as c:
            rate=c.execute("SELECT * FROM login_limits WHERE email=?",(email,)).fetchone()
            if rate and rate["blocked_until"]>time.time():raise AuthError("Слишком много попыток. Повторите через минуту.")
            row=c.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone()
            ok=verify_secret(password,row["salt"],row["password_hash"],row["iterations"]) if row else verify_secret(password,self.dummy_salt,self.dummy_hash)
            if not row or not ok:
                fails=(rate["failures"] if rate and rate["blocked_until"]==0 else 0)+1
                until=time.time()+60 if fails>=5 else 0
                c.execute("INSERT INTO login_limits VALUES(?,?,?) ON CONFLICT(email) DO UPDATE SET failures=excluded.failures,blocked_until=excluded.blocked_until",(email,fails,until))
                if row:self.add_audit(c,row["id"],"Неудачная попытка входа")
                # Commit failure counters before raising.
                c.commit();raise AuthError("Неверная почта или пароль.")
            c.execute("DELETE FROM login_limits WHERE email=?",(email,))
            self.add_audit(c,row["id"],"Вход в аккаунт")
        token=secrets.token_urlsafe(32)
        with self.lock:self.active[token]=row["id"]
        return Session(row["id"],token)
    def user(self,session):
        with self.lock:
            if not isinstance(session,Session) or self.active.get(session.token)!=session.user_id:
                raise AuthError("Войдите в аккаунт.")
        with self.db() as c:
            row=c.execute("SELECT * FROM users WHERE id=?",(session.user_id,)).fetchone()
        if not row:raise AuthError("Аккаунт не найден.")
        return self.safe(row)
    def logout(self,session):
        uid=None
        with self.lock:
            if isinstance(session,Session):uid=self.active.pop(session.token,None)
        if uid:
            try:
                with self.db() as c:self.add_audit(c,uid,"Выход из аккаунта")
            except sqlite3.Error:pass
    def invalidate(self,uid,keep=None):
        with self.lock:
            self.active={t:u for t,u in self.active.items() if u!=uid or t==keep}
    def update_profile(self,session,name,email,bio,password=""):
        current=self.user(session);name=name.strip();email=normalize_email(email);bio=bio.strip()
        if not name or len(name)>80 or len(bio)>600:raise AuthError("Имя — до 80 символов, описание — до 600.")
        with self.db() as c:
            row=c.execute("SELECT * FROM users WHERE id=?",(current["id"],)).fetchone()
            if email!=row["email"] and not verify_secret(password,row["salt"],row["password_hash"],row["iterations"]):
                raise AuthError("Для изменения почты введите текущий пароль.")
            try:c.execute("UPDATE users SET name=?,email=?,bio=? WHERE id=?",(name,email,bio,current["id"]))
            except sqlite3.IntegrityError:raise AuthError("Эта почта уже используется.")
            if email!=row["email"]:c.execute("DELETE FROM reset_codes WHERE user_id=?",(current["id"],))
            self.add_audit(c,current["id"],"Профиль обновлён")
        return self.user(session)
    def change_password(self,session,old,new,confirmation):
        current=self.user(session);valid_password(new)
        if new!=confirmation:raise AuthError("Новые пароли не совпадают.")
        with self.db() as c:
            row=c.execute("SELECT * FROM users WHERE id=?",(current["id"],)).fetchone()
            if not verify_secret(old,row["salt"],row["password_hash"],row["iterations"]):raise AuthError("Старый пароль неверный.")
            salt,digest=hash_secret(new)
            c.execute("UPDATE users SET salt=?,password_hash=?,iterations=? WHERE id=?",(salt,digest,ITERATIONS,current["id"]))
            c.execute("DELETE FROM reset_codes WHERE user_id=?",(current["id"],))
            self.add_audit(c,current["id"],"Пароль изменён")
        self.invalidate(current["id"],keep=session.token)
    def request_reset(self,email,send):
        """Не возвращает код UI. Функция send(email, code) вызывает реальный mail-service."""
        email=normalize_email(email);now=time.time()
        with self.db() as c:
            last=c.execute("SELECT last_request FROM recovery_limits WHERE email=?",(email,)).fetchone()
            if last and now-last[0]<60:raise AuthError("Повторный запрос возможен через 60 секунд.")
            c.execute("INSERT INTO recovery_limits VALUES(?,?) ON CONFLICT(email) DO UPDATE SET last_request=excluded.last_request",(email,now))
            user=c.execute("SELECT id,email FROM users WHERE email=?",(email,)).fetchone()
            code=f"{secrets.randbelow(100_000_000):08d}"
            salt,digest=hash_secret(code,iterations=150_000)
            if user:c.execute("""INSERT INTO reset_codes VALUES(?,?,?,?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET salt=excluded.salt,code_hash=excluded.code_hash,
                expires_at=excluded.expires_at,attempts=excluded.attempts,sent_at=excluded.sent_at""",(user["id"],salt,digest,now+600,5,now))
        if not user:return
        try:send(user["email"],code)
        except Exception:
            with self.db() as c:
                c.execute("DELETE FROM reset_codes WHERE user_id=? AND code_hash=?",(user["id"],digest));c.execute("DELETE FROM recovery_limits WHERE email=?",(email,))
            raise
        with self.db() as c:self.add_audit(c,user["id"],"Запрошено восстановление пароля")
    def reset_password(self,email,code,new,confirmation):
        email=normalize_email(email);valid_password(new)
        if new!=confirmation:raise AuthError("Новые пароли не совпадают.")
        with self.db() as c:
            # BEGIN IMMEDIATE prevents reuse across concurrent calls.
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("""SELECT r.*,u.id FROM reset_codes r JOIN users u ON r.user_id=u.id
                WHERE u.email=?""",(email,)).fetchone()
            if not row or row["expires_at"]<time.time() or row["attempts"]<=0:
                raise AuthError("Код недействителен или истёк. Запросите новый.")
            if not verify_secret(code.strip(),row["salt"],row["code_hash"],150_000):
                c.execute("UPDATE reset_codes SET attempts=attempts-1 WHERE user_id=?",(row["user_id"],))
                c.commit();raise AuthError("Неверный код подтверждения.")
            salt,digest=hash_secret(new)
            c.execute("UPDATE users SET salt=?,password_hash=?,iterations=? WHERE id=?",(salt,digest,ITERATIONS,row["user_id"]))
            c.execute("DELETE FROM reset_codes WHERE user_id=?",(row["user_id"],))
            c.execute("DELETE FROM login_limits WHERE email=?",(email,))
            self.add_audit(c,row["user_id"],"Пароль восстановлен")
        self.invalidate(row["user_id"])


    @staticmethod
    def add_audit(c,uid,event):
        # Только тип операции, без кодов, паролей и содержимого писем.
        c.execute("INSERT INTO account_audit(user_id,event) VALUES(?,?)",(uid,event))

    def require_admin(self,session):
        u=self.user(session)
        if u["role"]!="admin":raise AuthError("Доступ разрешён только администратору.")
        return u

    def create_first_admin(self,name,email,password,confirmation):
        """Только доверенная локальная CLI, недоступно из регистрации."""
        name=name.strip();email=normalize_email(email);valid_password(password)
        if not name or len(name)>80 or password!=confirmation:raise AuthError("Проверьте имя и подтверждение пароля.")
        salt,digest=hash_secret(password);uid=uuid.uuid4().hex
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():raise AuthError("Администратор уже создан.")
            if c.execute("SELECT 1 FROM users WHERE email=?",(email,)).fetchone():raise AuthError("Для администратора нужна отдельная, ещё не зарегистрированная почта.")
            c.execute("INSERT INTO users(id,name,email,salt,password_hash,iterations,role) VALUES(?,?,?,?,?,?,'admin')",(uid,name,email,salt,digest,ITERATIONS))
            self.add_audit(c,uid,"Создан администратор")
        return uid

    def admin_users(self,session,query=""):
        self.require_admin(session)
        with self.db() as c:
            rows=c.execute("""SELECT u.id,u.name,u.email,u.role,u.created_at,
                (SELECT MAX(a.created_at) FROM account_audit a WHERE a.user_id=u.id AND a.event='Вход в аккаунт') AS last_login
                FROM users u ORDER BY u.created_at DESC,u.name""").fetchall()
        q=query.strip().casefold()
        return [dict(x) for x in rows if not q or q in (x["name"]+" "+x["email"]).casefold()]

    def admin_history(self,session,uid,limit=1000):
        """Просмотр только метаданных; личная книга и сырой текст запросов не раскрываются."""
        self.require_admin(session)
        if not re.fullmatch(r"[0-9a-f]{32}",uid):raise AuthError("Аккаунт не найден.")
        limit=max(1,min(5000,int(limit)))
        with self.db() as c:
            if not c.execute("SELECT 1 FROM users WHERE id=?",(uid,)).fetchone():raise AuthError("Аккаунт не найден.")
            rows=[dict(x) for x in c.execute("SELECT created_at,event,'Аккаунт' AS source FROM account_audit WHERE user_id=? ORDER BY id DESC LIMIT ?",(uid,limit))]
        file=self.root/"users"/uid/"recipes.db"
        if file.is_file():
            try:
                with sqlite3.connect(file.resolve().as_uri()+"?mode=ro",uri=True) as conn:
                    conn.row_factory=sqlite3.Row
                    # Старые базы без operation_history не меняются при просмотре.
                    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='operation_history' AND type='table'").fetchone():
                        rows.extend(dict(x) for x in conn.execute("SELECT created_at,action AS event,'Книга' AS source FROM operation_history ORDER BY id DESC LIMIT ?",(limit,)))
            except sqlite3.Error as e:raise AuthError("Не удалось прочитать историю книги.") from e
        return sorted(rows,key=lambda x:x["created_at"],reverse=True)[:limit]

    def audit_admin(self,session,event):
        uid=self.require_admin(session)["id"]
        with self.db() as c:self.add_audit(c,uid,event)
