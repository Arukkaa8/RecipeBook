"""SQLite: сохраняет исходные рецепты, расширяет таблицу без потери записей."""
import sqlite3
from pathlib import Path
from contextlib import contextmanager
import shutil
import uuid
import json
import re

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "recipes.db"
TEMPLATE_DB = DB_PATH
ACTIVE_USER = None
USER_PHOTOS = BASE_DIR/"assets"/"user"
ASSETS = BASE_DIR / "assets"
CATEGORIES = ["Завтрак", "Основное блюдо", "Суп", "Салат", "Десерт", "Гарнир", "Выпечка", "Другое"]
COLLECTIONS = ["На каждый день", "Завтраки без спешки", "Сладкие моменты", "Семейные рецепты"]
DIFFICULTIES = ["Легко", "Средне", "Сложно"]

def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.create_function("fold",1,lambda text: str(text or "").casefold().replace("ё","е"),deterministic=True)
    return conn

@contextmanager
def session():
    conn = get_connection()
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def initialize_database():
    with session() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS recipes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            category TEXT NOT NULL, ingredients TEXT NOT NULL, cooking_time INTEGER NOT NULL,
            servings INTEGER NOT NULL, instructions TEXT NOT NULL, image TEXT DEFAULT '',
            is_favorite INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        before = {x["name"] for x in c.execute("PRAGMA table_info(recipes)")}
        extra = {
          "description": "TEXT NOT NULL DEFAULT ''", "difficulty": "TEXT NOT NULL DEFAULT 'Легко'",
          "collection": "TEXT NOT NULL DEFAULT ''", "notes": "TEXT NOT NULL DEFAULT ''",
          "source": "TEXT NOT NULL DEFAULT ''", "source_url": "TEXT NOT NULL DEFAULT ''",
          "is_planned": "INTEGER NOT NULL DEFAULT 0", "is_draft": "INTEGER NOT NULL DEFAULT 0",
          "rating": "INTEGER NOT NULL DEFAULT 0 CHECK(rating BETWEEN 0 AND 5)",
        }
        for key, typ in extra.items():
            if key not in before:
                c.execute(f"ALTER TABLE recipes ADD COLUMN {key} {typ}")
        c.execute("CREATE TABLE IF NOT EXISTS collections (name TEXT PRIMARY KEY)")
        c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        if not c.execute("SELECT 1 FROM settings WHERE key='initialized'").fetchone():
            c.executemany("INSERT OR IGNORE INTO collections VALUES (?)", [(x,) for x in COLLECTIONS])
            if not c.execute("SELECT 1 FROM recipes").fetchone():
                c.executemany("""INSERT INTO recipes(title,category,ingredients,cooking_time,servings,instructions)
                  VALUES (?,?,?,?,?,?)""", [
                  ("Паста с томатами и базиликом","Основное блюдо","Паста 150 г; томаты 2 шт.; базилик 10 г",25,2,"Отварить пасту.\nПриготовить томатный соус.\nСмешать и добавить базилик."),
                  ("Сырники с ягодами","Завтрак","Творог 200 г; яйцо 1 шт.; мука 40 г",20,2,"Смешать ингредиенты.\nСформировать сырники.\nОбжарить до готовности."),
                  ("Тыквенный суп с имбирём","Суп","Тыква 300 г; морковь 1 шт.; имбирь 10 г",35,3,"Нарезать овощи.\nОтварить до мягкости.\nДобавить имбирь и измельчить."),
                  ("Салат с печёной свёклой","Салат","Свёкла 2 шт.; сыр 50 г; зелень 20 г",30,2,"Запечь свёклу.\nНарезать и смешать ингредиенты."),
                  ("Курица с овощами","Основное блюдо","Курица 300 г; перец 1 шт.; морковь 1 шт.",40,2,"Нарезать продукты.\nОбжарить курицу и тушить с овощами до готовности."),
                  ("Лосось с лимоном","Основное блюдо","Лосось 250 г; лимон 1 шт.; специи",30,2,"Подготовить рыбу.\nДобавить лимон и специи.\nЗапечь до готовности."),
                ])
            # Дополнительный демонстрационный рецепт из предоставленного макета.
            if not c.execute("SELECT 1 FROM recipes WHERE title LIKE 'Галета с грушей%'").fetchone():
                c.execute("""INSERT INTO recipes(title,category,ingredients,cooking_time,servings,instructions,
                            difficulty,collection,description,source,image)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    ("Галета с грушей и миндалём","Десерт","Мука 180 г; масло 100 г; груша 2 шт.; миндаль 30 г; сахар 40 г",55,6,
                     "Замесить тесто и охладить.\nНарезать груши.\nРаскатать тесто, выложить начинку и загнуть края.\nВыпекать при 180 °C до готовности.",
                     "Средне",COLLECTIONS[2],"Хрустящее тесто, нежная груша и миндаль.","Демонстрационный рецепт","assets/galette.jpg"))
            c.execute("UPDATE recipes SET collection=? WHERE collection='' AND category='Завтрак'", (COLLECTIONS[1],))
            c.execute("UPDATE recipes SET collection=? WHERE collection='' AND category IN ('Десерт','Выпечка')", (COLLECTIONS[2],))
            c.execute("UPDATE recipes SET collection=? WHERE collection=''", (COLLECTIONS[0],))
            c.execute("INSERT INTO settings VALUES ('initialized','1')")
        c.execute("""CREATE TABLE IF NOT EXISTS meal_plan (
            id INTEGER PRIMARY KEY, day TEXT NOT NULL, meal TEXT NOT NULL,
            recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
            portions INTEGER NOT NULL CHECK(portions>0), UNIQUE(day,meal,recipe_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS shopping_items (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE,
            checked INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'Вручную')""")
        c.execute("""CREATE TABLE IF NOT EXISTS view_history (
            recipe_id INTEGER PRIMARY KEY REFERENCES recipes(id) ON DELETE CASCADE,
            views INTEGER NOT NULL DEFAULT 1, last_viewed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("""CREATE TABLE IF NOT EXISTS analysis_history(
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            products TEXT NOT NULL, time_limit INTEGER NOT NULL, difficulty TEXT NOT NULL,
            weights_json TEXT NOT NULL, results_json TEXT NOT NULL, best_title TEXT NOT NULL,
            best_score REAL NOT NULL, alternatives INTEGER NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS operation_history(
            id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            action TEXT NOT NULL, detail TEXT NOT NULL,
            analysis_id INTEGER REFERENCES analysis_history(id) ON DELETE SET NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_recipes_category ON recipes(category)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_operations_action ON operation_history(action)")
        from recipe_catalog import upgrade_catalog
        upgrade_catalog(c)
        for x in c.execute("SELECT DISTINCT collection FROM recipes WHERE collection<>''"):
            c.execute("INSERT OR IGNORE INTO collections VALUES (?)", (x[0],))

def get_all_recipes():
    with session() as c:
        return [dict(r) for r in c.execute("SELECT * FROM recipes ORDER BY id")]

def get_recipe(recipe_id):
    with session() as c:
        row = c.execute("SELECT * FROM recipes WHERE id=?", (recipe_id,)).fetchone()
        return dict(row) if row else None

FIELDS = ("title","category","ingredients","cooking_time","servings","instructions","image",
          "description","difficulty","collection","notes","source","source_url","is_draft")

def save_recipe(data, recipe_id=None):
    vals = [data.get(k, "") for k in FIELDS]
    if not str(data.get("title","")).strip():
        raise ValueError("Укажите название рецепта.")
    if not data.get("is_draft") and (not str(data.get("ingredients","")).strip() or not str(data.get("instructions","")).strip()):
        raise ValueError("Заполните ингредиенты и способ приготовления.")
    if int(data.get("cooking_time",0)) <= 0 or int(data.get("servings",0)) <= 0:
        raise ValueError("Время и число порций должны быть положительными.")
    with session() as c:
        if recipe_id is None:
            cur = c.execute(f"INSERT INTO recipes ({','.join(FIELDS)}) VALUES ({','.join('?' for _ in FIELDS)})", vals)
            add_event(c,"Добавление рецепта",str(data.get("title","")))
            return cur.lastrowid
        c.execute("UPDATE recipes SET "+",".join(f"{k}=?" for k in FIELDS)+" WHERE id=?", vals+[recipe_id])
        add_event(c,"Редактирование рецепта",str(data.get("title","")))
        return recipe_id

def delete_recipe(recipe_id):
    with session() as c:
        r=c.execute("SELECT title FROM recipes WHERE id=?",(recipe_id,)).fetchone()
        c.execute("DELETE FROM recipes WHERE id=?", (recipe_id,))
        if r:add_event(c,"Удаление рецепта",r[0])

def toggle(recipe_id, field):
    if field not in ("is_favorite","is_planned"):
        raise ValueError("Недопустимое поле")
    with session() as c:
        c.execute(f"UPDATE recipes SET {field}=1-{field} WHERE id=?", (recipe_id,))
        r=c.execute("SELECT title FROM recipes WHERE id=?",(recipe_id,)).fetchone()
        if r:add_event(c,"Избранное" if field=="is_favorite" else "План приготовления",r[0])

def toggle_favorite(recipe_id):
    toggle(recipe_id,"is_favorite")

def get_collections():
    with session() as c:
        return [r[0] for r in c.execute("SELECT name FROM collections ORDER BY rowid")]

def add_collection(name):
    name = name.strip()
    if not name:
        raise ValueError("Введите название коллекции.")
    with session() as c:
        c.execute("INSERT INTO collections VALUES (?)",(name,));add_event(c,"Коллекция",name)

DEFAULT_IMAGES = {"паста с томатами":"pasta.jpg", "сырники":"syrniki.jpg",
    "тыквенный суп":"pumpkin.jpg","салат с печёной":"salad.jpg","галета":"galette.jpg","лосось":"salmon.jpg",
    "курица с овощами":"chicken.jpg","омлет":"omelet.jpg","паста карбонара":"carbonara.jpg"}

def image_for(recipe):
    value = recipe.get("image") or ""
    if value == "__none__":
        return None
    if value:
        if value.startswith("user_photos/"):
            fn=Path(value).name
            candidate=USER_PHOTOS/fn
            return candidate if candidate.is_file() else None
        # Папки других профилей не используются для изображений.
        if value.replace("\\","/").startswith("data/users/"):
            return None
        if value in {f"assets/{fn}" for fn in DEFAULT_IMAGES.values()}:
            refreshed=ASSETS/"internet"/Path(value).name
            if refreshed.is_file(): return refreshed
        p = Path(value)
        if not p.is_absolute():
            p = BASE_DIR / p
        if p.is_file():
            return p
    # В старой БД записаны абсолютные пути Windows; запасные фото взяты из макетов.
    if value or recipe.get("id") in (1,2,3,4,5,6,7,9,10):
        title = recipe.get("title","").casefold()
        for prefix, fn in DEFAULT_IMAGES.items():
            if title.startswith(prefix):
                p = ASSETS / "internet" / fn
                if p.is_file(): return p
                p = ASSETS / fn
                if p.is_file(): return p
    return None

def import_image(path):
    src = Path(path)
    if not src.is_file():
        raise ValueError("Файл не найден.")
    dest = USER_PHOTOS / (uuid.uuid4().hex+src.suffix.lower())
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dest)
    return "user_photos/"+dest.name


def activate_account(root,user_id,template=None):
    """Изолированная SQLite-книга каждого профиля. Вызывается после проверки сеанса."""
    global DB_PATH,DB_DIR,USER_PHOTOS,ACTIVE_USER
    if not re.fullmatch(r"[0-9a-f]{32}",user_id):raise ValueError("Недопустимый ID аккаунта")
    folder=Path(root)/"users"/user_id
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/"recipes.db"
    if not target.exists():
        src=Path(template or TEMPLATE_DB)
        if not src.is_file():raise ValueError("Не обнаружена демонстрационная база.")
        shutil.copyfile(src,target)
    DB_PATH=target;DB_DIR=folder;USER_PHOTOS=folder/"photos";ACTIVE_USER=user_id
    initialize_database()

def deactivate_account():
    global DB_PATH,DB_DIR,USER_PHOTOS,ACTIVE_USER
    DB_PATH=TEMPLATE_DB;DB_DIR=TEMPLATE_DB.parent;USER_PHOTOS=ASSETS/"user";ACTIVE_USER=None

def add_event(c,action,detail="",analysis_id=None):
    c.execute("INSERT INTO operation_history(action,detail,analysis_id) VALUES(?,?,?)",(str(action),str(detail)[:4000],analysis_id))

def log_operation(action,detail="",analysis_id=None):
    with session() as c:add_event(c,action,detail,analysis_id)

def save_analysis(products,time_limit,difficulty,weights,results):
    with session() as c:
        best=results[0] if results else None
        cur=c.execute("""INSERT INTO analysis_history(products,time_limit,difficulty,weights_json,results_json,best_title,best_score,alternatives)
            VALUES(?,?,?,?,?,?,?,?)""",(products,time_limit,difficulty,json.dumps(weights),json.dumps(results,ensure_ascii=False),
            best["recipe"]["title"] if best else "Нет вариантов",best["score"] if best else 0,len(results)))
        aid=cur.lastrowid
        add_event(c,"ИИ-подбор",f"{products} | {best['recipe']['title'] if best else 'Нет вариантов'}",aid)
        return aid

def list_analyses():
    with session() as c:return [dict(r) for r in c.execute("SELECT id,created_at,products,best_title,best_score,alternatives FROM analysis_history ORDER BY id DESC")]

def get_analysis(aid):
    with session() as c:
        row=c.execute("SELECT * FROM analysis_history WHERE id=?",(aid,)).fetchone()
    if not row:return None
    d=dict(row);d["weights"]=json.loads(d["weights_json"]);d["results"]=json.loads(d["results_json"]);return d

def list_operations(text="",action="",start=None,end=None):
    q="SELECT * FROM operation_history WHERE 1=1";params=[]
    if text.strip():
        q+=" AND instr(fold(action||' '||detail),fold(?))>0";params.append(text.strip())
    if action and action!="Все действия":q+=" AND action=?";params.append(action)
    if start:q+=" AND date(created_at)>=?";params.append(str(start))
    if end:q+=" AND date(created_at)<=?";params.append(str(end))
    q+=" ORDER BY id DESC"
    with session() as c:return [dict(r) for r in c.execute(q,params)]

def operation_types():
    with session() as c:return [r[0] for r in c.execute("SELECT DISTINCT action FROM operation_history ORDER BY action")]

def search_recipes(section="Главная",query="",category="",max_time=None,difficulty="",sort=0):
    clauses=["is_draft=?" ];values=[int(section=="Черновики")]
    if section=="Избранное":clauses.append("is_favorite=1")
    if section=="Хочу приготовить":clauses.append("is_planned=1")
    if section in get_collections():clauses.append("collection=?");values.append(section)
    if query.strip():clauses.append("instr(fold(title||' '||ingredients),fold(?))>0");values.append(query.strip())
    if category and category!="Все категории":clauses.append("category=?");values.append(category)
    if max_time is not None:clauses.append("cooking_time<=?");values.append(max_time)
    if difficulty and difficulty!="Любая сложность":clauses.append("difficulty=?");values.append(difficulty)
    ordering=["CASE id WHEN 1 THEN 1 WHEN 2 THEN 2 WHEN 3 THEN 3 WHEN 4 THEN 4 WHEN 10 THEN 5 WHEN 6 THEN 6 ELSE 100 END,id",
              "id DESC","cooking_time,id","fold(title),id","rating DESC,id"]
    with session() as c:
        return [dict(r) for r in c.execute("SELECT * FROM recipes WHERE "+" AND ".join(clauses)+" ORDER BY "+ordering[max(0,min(int(sort),4))],values)]
