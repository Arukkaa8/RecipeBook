"""Локальная ML-модель k ближайших соседей (k=1) и взвешенная оценка альтернатив.
Модель обучается на размеченных вариантах названий продуктов и словаре из БД.
Без сети, ключей и внешних сервисов.
"""
from collections import Counter
import re
import math

ALIASES = [
    ("томаты", "томат,томаты,помидор,помидоры,помидорки,томаты черри,помидоры черри"),
    ("яйцо", "яйцо,яйца,яиц,куриные яйца,яйцо куриное"),
    ("паста", "паста,макароны,спагетти,пенне,ригатони"),
    ("творог", "творог,творожок,творога"),
    ("мука", "мука,муки,пшеничная мука"),
    ("сыр", "сыр,сыра,твёрдый сыр"),
    ("морковь", "морковь,морковка,моркови"),
    ("свёкла", "свекла,свёкла,свеклы,свеколка"),
    ("курица", "курица,курицу,куриное филе,куриное мясо,куриная грудка"),
    ("масло", "масло,масла,сливочное масло"),
    ("груша", "груша,груши"),
    ("сахар", "сахар,сахара,сахарный песок"),
    ("перец", "перец,сладкий перец,болгарский перец"),
    ("лимон", "лимон,лимоны,лимона"),
    ("лосось", "лосось,лосося,филе лосося"),
    ("молоко", "молоко,молока"),
    ("зелень", "зелень,зелени"),
    ("базилик", "базилик,базилика"),
    ("имбирь", "имбирь,имбиря"),
    ("тыква", "тыква,тыквы"),
    ("миндаль", "миндаль,миндаля"),
]
def normalize(s):
    s = s.casefold().replace("ё","е")
    return " ".join(re.findall(r"[а-яa-z]+",s))

def ingredient_name(line):
    line = re.split(r"\s*\d", line.strip(), maxsplit=1)[0]
    line = re.sub(r"\s+(по вкусу|щепотка|немного)\s*$","",line,flags=re.I)
    return normalize(line)

def split_ingredients(text):
    return [v for v in dict.fromkeys(ingredient_name(x) for x in re.split(r"[;\n,]+",text)) if v]

def grams(s):
    s = "^"+s+"$"
    return Counter(s[i:i+n] for n in (2,3) for i in range(max(0,len(s)-n+1)))

class IngredientKNN:
    def fit(self, recipes):
        self.points = []
        known = {}
        for label, words in ALIASES:
            canonical = normalize(label)
            for word in words.split(","):
                known[normalize(word)] = canonical
                self.points.append((normalize(word),canonical))
        for recipe in recipes:
            for word in split_ingredients(recipe["ingredients"]):
                self.points.append((word,known.get(word,word)))
        self.vectors = [(grams(word),label,word) for word,label in dict.fromkeys(self.points)]
        return self

    def predict(self, text):
        """Класс ближайшего обучающего примера; отказ при слабом сходстве."""
        text = normalize(text)
        if not text:
            return "",0.0
        vector = grams(text)
        n = math.sqrt(sum(v*v for v in vector.values()))
        best = (0.0,text)
        for candidate,label,_ in self.vectors:
            dot = sum(v*candidate.get(k,0) for k,v in vector.items())
            denom = n*math.sqrt(sum(v*v for v in candidate.values()))
            score = dot/denom if denom else 0
            if score > best[0]:
                best = (score,label)
        return (best[1] if best[0] >= 0.58 else text, best[0])

def rank_recipes(recipes, products, limit, difficulty="Любая", weights=(60,25,15)):
    recipes = [r for r in recipes if not r.get("is_draft")]
    if limit <= 0 or any(w<0 for w in weights) or sum(weights)<=0:
        raise ValueError("Укажите положительный лимит времени и ненулевые веса.")
    if len(weights) not in (3,4):
        raise ValueError("Нужно три или четыре веса.")
    total = sum(weights)
    weights = [w/total for w in weights]
    rated = {}
    for r in recipes:
        if r.get("rating",0):
            rated.setdefault(r["category"],[]).append(r["rating"]/5)

    model = IngredientKNN().fit(recipes)
    available = split_ingredients(products)
    if not available:
        raise ValueError("Введите имеющиеся продукты через запятую.")
    predictions = [(x,*model.predict(x)) for x in available]
    available_labels = {label for _,label,_ in predictions}
    result = []
    for recipe in recipes:
        required = split_ingredients(recipe["ingredients"])
        if not required:
            continue
        mapped = [(x,model.predict(x)[0]) for x in required]
        matched = [x for x,label in mapped if label in available_labels]
        missing = [x for x,label in mapped if label not in available_labels]
        coverage = len(matched)/len(required)
        time_score = min(1,limit/max(1,recipe["cooking_time"]))
        diff_score = 1.0 if difficulty=="Любая" or recipe.get("difficulty","Легко")==difficulty else 0.0
        category_ratings=rated.get(recipe["category"],[])
        preference = recipe.get("rating",0)/5 if recipe.get("rating",0) else (.5+.6*(sum(category_ratings)/len(category_ratings)-.5) if category_ratings else .5)
        score = 100*sum(w*v for w,v in zip(weights,(coverage,time_score,diff_score,preference)))
        result.append(dict(recipe=recipe,score=score,coverage=coverage,time=time_score,difficulty=diff_score,
            matched=matched,missing=missing,within_time=recipe["cooking_time"]<=limit,
            recognized=predictions,weights=weights,preference=preference,preference_source=("оценка рецепта" if recipe.get("rating",0) else "средняя оценка категории" if category_ratings else "нейтральное значение"),substitutions=substitutions_for(missing,available_labels,model)))
    return sorted(result,key=lambda r:(-r["score"],-r["coverage"],r["recipe"]["cooking_time"],r["recipe"]["id"]))


# Справочник возможных кулинарных замен. Не подменяет решение пользователя.
SUBSTITUTES = {
    "паста": ["макароны","спагетти"],
    "томат": ["томатная паста","помидоры"],
    "томаты": ["томатная паста","консервированные томаты"],
    "базилик": ["петрушка","орегано"],
    "зелень": ["петрушка","укроп"],
    "лимон": ["лайм"],
    "груша": ["яблоко"],
    "миндаль": ["грецкий орех"],
    "морковь": ["тыква"],
    "сливочное масло": ["растительное масло"],
    "молоко": ["сливки","растительное молоко"],
    "творог": ["рикотта"],
}
def substitutions_for(missing,have,model):
    result=[]
    for item in missing:
        canonical=model.predict(item)[0]
        for alt in SUBSTITUTES.get(canonical,[]):
            if model.predict(alt)[0] in have:
                result.append((item,alt))
    return list(dict.fromkeys(result))
