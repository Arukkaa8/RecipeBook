"""Дополнительные данные: рейтинг, история, календарь, покупки, настройки, резервная копия."""
from datetime import date, datetime, timedelta
from contextlib import closing
from pathlib import Path
import sqlite3
import re
import database as db
from recommender import IngredientKNN, normalize, ingredient_name, split_ingredients

MEALS=("Завтрак","Обед","Ужин","Перекус")
def get_setting(key,default=""):
    with db.session() as c:
        x=c.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        return x[0] if x else default

def set_setting(key,value):
    with db.session() as c:
        c.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,str(value)))

def set_rating(rid,value):
    if not 0<=value<=5: raise ValueError("Оценка от 0 до 5")
    with db.session() as c:
        c.execute("UPDATE recipes SET rating=? WHERE id=?",(value,rid));db.add_event(c,"Оценка рецепта",f"Рецепт №{rid}: {value}/5")

def track_view(rid):
    with db.session() as c:
        c.execute("""INSERT INTO view_history(recipe_id,last_viewed) VALUES (?,CURRENT_TIMESTAMP)
            ON CONFLICT(recipe_id) DO UPDATE SET views=views+1,last_viewed=CURRENT_TIMESTAMP""",(rid,))
        r=c.execute("SELECT title FROM recipes WHERE id=?",(rid,)).fetchone()
        if r:db.add_event(c,"Просмотр рецепта",r[0])

def history():
    with db.session() as c:
        return [dict(x) for x in c.execute("""SELECT r.*,h.views,h.last_viewed FROM view_history h
           JOIN recipes r ON r.id=h.recipe_id ORDER BY h.last_viewed DESC,h.rowid DESC""")]

def clear_history():
    with db.session() as c: c.execute("DELETE FROM view_history");db.add_event(c,"История просмотров","История очищена")

def plan_range(start,end):
    with db.session() as c:
        return [dict(x) for x in c.execute("""SELECT p.id AS plan_id,p.day,p.meal,p.portions,r.*
            FROM meal_plan p JOIN recipes r ON p.recipe_id=r.id WHERE day BETWEEN ? AND ?
            ORDER BY day, CASE meal WHEN 'Завтрак' THEN 0 WHEN 'Обед' THEN 1 WHEN 'Ужин' THEN 2 ELSE 3 END,p.id""",(str(start),str(end)))]

def plan_add(day,meal,rid,portions):
    date.fromisoformat(str(day))
    if meal not in MEALS or not 1<=int(portions)<=100: raise ValueError("Проверьте приём пищи и порции.")
    with db.session() as c:
        r=c.execute("SELECT is_draft FROM recipes WHERE id=?",(rid,)).fetchone()
        if not r or r[0]: raise ValueError("Выберите сохранённый рецепт.")
        c.execute("""INSERT INTO meal_plan(day,meal,recipe_id,portions) VALUES(?,?,?,?)
            ON CONFLICT(day,meal,recipe_id) DO UPDATE SET portions=excluded.portions""",(str(day),meal,rid,int(portions)))
        db.add_event(c,"Календарь",f"{day} · {meal} · рецепт №{rid}")

def plan_remove(pid):
    with db.session() as c:
        c.execute("DELETE FROM meal_plan WHERE id=?",(pid,));db.add_event(c,"Календарь","Удалено блюдо из плана")

def shopping_list():
    with db.session() as c: return [dict(x) for x in c.execute("SELECT * FROM shopping_items ORDER BY checked,id")]

def shopping_add(names,source="Вручную"):
    """Продукты дедуплицируются по распознанному имени; количество не рассчитывается."""
    recipes=db.get_all_recipes(); model=IngredientKNN().fit(recipes)
    added=0
    with db.session() as c:
        for name in names:
            name=name.strip()
            key=model.predict(ingredient_name(name))[0]
            if not key: continue
            cur=c.execute("INSERT OR IGNORE INTO shopping_items(name,name_key,source) VALUES (?,?,?)",(name,key,source))
            added+=cur.rowcount
        if added:db.add_event(c,"Список покупок",f"{source}: добавлено {added}")
    return added

def shopping_check(i,v):
    with db.session() as c: c.execute("UPDATE shopping_items SET checked=? WHERE id=?",(int(v),i));db.add_event(c,"Список покупок",f"Позиция №{i}: "+("куплено" if v else "не куплено"))

def shopping_remove(i):
    with db.session() as c: c.execute("DELETE FROM shopping_items WHERE id=?",(i,));db.add_event(c,"Список покупок",f"Удалена позиция №{i}")

def shopping_clear_done():
    with db.session() as c: c.execute("DELETE FROM shopping_items WHERE checked=1");db.add_event(c,"Список покупок","Купленные продукты удалены")

def shopping_from_plan(start,end,available):
    recipes=db.get_all_recipes(); m=IngredientKNN().fit(recipes)
    have={m.predict(x)[0] for x in split_ingredients(available)}
    needed=[]
    for r in plan_range(start,end):
        needed.extend(x for x in split_ingredients(r["ingredients"]) if m.predict(x)[0] not in have)
    return shopping_add(needed,"Календарь")

def backup_database(path):
    path=Path(path)
    if path.resolve()==db.DB_PATH.resolve(): raise ValueError("Выберите другой файл резервной копии.")
    path.parent.mkdir(parents=True,exist_ok=True)
    # Запись во временный файл с атомарной заменой.
    temp=path.with_name(path.name+".tmp")
    try:
        if temp.exists(): temp.unlink()
        with db.session() as source, closing(sqlite3.connect(temp)) as target:
            source.backup(target)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return path

def restore_database(path):
    source=Path(path)
    if source.resolve()==db.DB_PATH.resolve(): raise ValueError("Это текущая база.")
    with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as c:
        cols={r[1] for r in c.execute("PRAGMA table_info(recipes)")}
        required={"id","title","category","ingredients","cooking_time","servings","instructions","image","is_favorite","created_at"}
        if not required<=cols or c.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
            raise ValueError("Файл не является корректной базой Щепотки.")
        # Сохраняем авто-копию текущих данных до восстановления.
        safety=db.DB_PATH.parent/("before_restore_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".db")
        backup_database(safety)
        with db.session() as target:
            c.backup(target)
    db.initialize_database()
    db.log_operation("Резервная копия","Данные восстановлены из копии")
    return safety
