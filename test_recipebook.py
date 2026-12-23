"""Автоматические тесты. Исходная база пользователя НЕ меняется."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch
import database as db
from recommender import rank_recipes, IngredientKNN
from PySide6.QtWidgets import QApplication,QMessageBox
from test_support import authorized_window

class RecipeBookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.original=db.DB_PATH
        db.DB_PATH=Path(self.temp.name)/"recipes.db"
        shutil.copyfile(self.original,db.DB_PATH)
        db.initialize_database()
    def tearDown(self):
        db.DB_PATH=self.original
        self.temp.cleanup()
    def data(self,**kwargs):
        d=dict(title="Тестовый рецепт",category="Другое",ingredients="Яйца 2 шт.; молоко 30 мл",
               cooking_time=15,servings=2,instructions="Смешать",image="",description="",difficulty="Легко",
               collection="",notes="",source="",source_url="",is_draft=0)
        d.update(kwargs); return d
    def test_crud_persistence(self):
        rid=db.save_recipe(self.data())
        self.assertEqual(db.get_recipe(rid)["title"],"Тестовый рецепт")
        db.save_recipe(self.data(title="Изменённый рецепт"),rid)
        db.initialize_database()
        self.assertEqual(db.get_recipe(rid)["title"],"Изменённый рецепт")
        db.toggle(rid,"is_favorite"); db.toggle(rid,"is_planned")
        self.assertEqual(db.get_recipe(rid)["is_favorite"],1)
        self.assertEqual(db.get_recipe(rid)["is_planned"],1)
        db.delete_recipe(rid); self.assertIsNone(db.get_recipe(rid))
    def test_required_validation(self):
        for values in [{"title":""},{"ingredients":""},{"instructions":""},{"cooking_time":0},{"servings":0}]:
            with self.subTest(values=values),self.assertRaises(ValueError): db.save_recipe(self.data(**values))
    def test_draft(self):
        rid=db.save_recipe(self.data(is_draft=1,ingredients="",instructions=""))
        self.assertEqual(db.get_recipe(rid)["is_draft"],1)
        self.assertNotIn(rid,[r["recipe"]["id"] for r in rank_recipes(db.get_all_recipes(),"яйца",30)])
    def test_collections(self):
        db.add_collection("Новая коллекция")
        self.assertIn("Новая коллекция",db.get_collections())
    def test_ai_three_sets(self):
        cases=[("помидоры, макароны, базилик",30,"Паста с томатами и базиликом"),
               ("творог, яйца, мука",25,"Сырники с ягодами"),
               ("тыква, морковка, имбирь",45,"Тыквенный суп с имбирём")]
        for products,minutes,title in cases:
            with self.subTest(products=products):
                res=rank_recipes(db.get_all_recipes(),products,minutes)
                self.assertEqual(res[0]["recipe"]["title"],title)
                self.assertAlmostEqual(res[0]["score"],100)
                self.assertEqual(res[0]["missing"],[])
    def test_ai_edge_cases(self):
        res=rank_recipes(db.get_all_recipes(),"абрикос",10)
        self.assertTrue(all(x["coverage"]==0 for x in res))
        with self.assertRaises(ValueError): rank_recipes(db.get_all_recipes(),"",30)
        with self.assertRaises(ValueError): rank_recipes(db.get_all_recipes(),"яйцо",30,weights=(0,0,0))
        # Изменение веса времени меняет оценку: 15-минутный рецепт выше 25-минутного.
        res=rank_recipes(db.get_all_recipes(),"томаты",15,weights=(0,100,0))
        self.assertLessEqual(res[0]["recipe"]["cooking_time"],15)
    def test_knn_unseen_variant(self):
        model=IngredientKNN().fit(db.get_all_recipes())
        name,score=model.predict("помидорчик")
        self.assertEqual(name,"томаты"); self.assertGreaterEqual(score,.58)
    def test_gui_workflow(self):
        w=authorized_window(self.temp.name,db.DB_PATH); w.show(); self.app.processEvents()
        try:
            page=w.stack.currentWidget(); page.search.setText("тыквенный")
            self.assertEqual(len(page.filtered()),1)
            page.search.clear(); page.category.setCurrentText("Завтрак")
            self.assertTrue(all(r["category"]=="Завтрак" for r in page.filtered()))
            page.time.setCurrentText("До 15 мин"); self.assertTrue(all(r["cooking_time"]<=15 for r in page.filtered()))
            w.open_form(); form=w.stack.currentWidget()
            form.title.setText("GUI тест"); form.ingredient_rows[0][1].setText("Яйцо 1 шт."); form.step_rows[0][1].setPlainText("Приготовить")
            form.save(); recipe=next(r for r in db.get_all_recipes() if r["title"]=="GUI тест")
            w.open_recipe_details(recipe); detail=w.stack.currentWidget()
            detail.change("is_favorite"); self.assertEqual(db.get_recipe(recipe["id"])["is_favorite"],1)
            w.open_form(db.get_recipe(recipe["id"])); form=w.stack.currentWidget(); form.title.setText("GUI изменён"); form.save()
            self.assertEqual(db.get_recipe(recipe["id"])["title"],"GUI изменён")
            w.show_ai(); ai=w.stack.currentWidget(); ai.products.setText("помидоры, макароны, базилик"); ai.calculate()
            self.assertGreater(ai.table.rowCount(),0); self.assertIn("100",ai.summary.text())
            with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
                w.remove_recipe(recipe["id"])
            self.assertIsNone(db.get_recipe(recipe["id"]))
        finally:
            w.close(); self.app.processEvents()

if __name__=="__main__":
    unittest.main(verbosity=2)
