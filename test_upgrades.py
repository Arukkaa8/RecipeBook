"""Дополнительные тесты V2 на временной копии базы."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest,tempfile,shutil
from pathlib import Path
from datetime import date,timedelta
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEventLoop,QTimer
from PySide6.QtGui import QPdfWriter
import database as db
from extras import *
from test_support import authorized_window
from extra_pages import CookTimer,PlanDialog
from recommender import rank_recipes

class UpgradeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.old=db.DB_PATH;db.DB_PATH=Path(self.temp.name)/"recipes.db";shutil.copyfile(self.old,db.DB_PATH);db.initialize_database()
    def tearDown(self):db.DB_PATH=self.old;self.temp.cleanup()
    def test_calendar_and_shop(self):
        d=date.today();plan_add(d,"Ужин",1,3)
        self.assertEqual(plan_range(d,d)[0]["portions"],3)
        plan_add(d,"Ужин",1,4);self.assertEqual(len(plan_range(d,d)),1)
        self.assertEqual(plan_range(d,d)[0]["portions"],4)
        self.assertEqual(shopping_from_plan(d,d,"макароны, базилик"),1)
        items=shopping_list();self.assertEqual(len(items),1);self.assertIn("томат",items[0]["name"])
        self.assertEqual(shopping_add(["помидоры"]),0)
        shopping_check(items[0]["id"],True);self.assertEqual(shopping_list()[0]["checked"],1)
        shopping_clear_done();self.assertFalse(shopping_list())
        plan_remove(plan_range(d,d)[0]["plan_id"]);self.assertFalse(plan_range(d,d))
    def test_history_and_rating(self):
        track_view(1);track_view(1);self.assertEqual(history()[0]["views"],2)
        set_rating(1,5);self.assertEqual(db.get_recipe(1)["rating"],5)
        db.delete_recipe(1);self.assertFalse(history())
    def test_ai_personalization_and_substitutions(self):
        set_rating(2,5);set_rating(1,1)
        results=rank_recipes(db.get_all_recipes(),"помидоры, макароны, базилик",30,weights=(0,0,0,100))
        self.assertAlmostEqual(results[0]["score"],100);self.assertEqual(results[0]["recipe"]["id"],2)
        result=next(x for x in rank_recipes(db.get_all_recipes(),"паста, томаты, орегано",30) if x["recipe"]["id"]==1)
        self.assertIn(("базилик","орегано"),result["substitutions"])
        self.assertIn("базилик",result["missing"])
    def test_backup_restore(self):
        path=Path(self.temp.name)/"backup.db";set_rating(1,4);backup_database(path)
        set_rating(1,1);safe=restore_database(path)
        self.assertTrue(safe.exists());self.assertEqual(db.get_recipe(1)["rating"],4)
        with self.assertRaises(ValueError):backup_database(db.DB_PATH)
    def test_settings_theme(self):
        set_setting("theme","dark");self.assertEqual(get_setting("theme"),"dark")
        w=authorized_window(self.temp.name,db.DB_PATH);self.assertTrue(w.dark);w.change_theme(False);self.assertEqual(get_setting("theme"),"light");w.close()
    def test_timer(self):
        timer=CookTimer();ended=[];timer.finished.connect(lambda:ended.append(True))
        timer.set_seconds(1);timer.start()
        loop=QEventLoop();QTimer.singleShot(1450,loop.quit);loop.exec()
        self.assertEqual(timer.seconds,0);self.assertTrue(ended);self.assertFalse(timer.running)
        timer.set_seconds(20);timer.start();timer.pause();self.assertFalse(timer.running);self.assertGreater(timer.seconds,0)
    def test_gui_pages_and_pdf(self):
        w=authorized_window(self.temp.name,db.DB_PATH);w.show();self.app.processEvents()
        try:
            for name in ("Календарь","Покупки","История","Статистика","Таймер","Настройки","ИИ-подбор"):
                w.navigate(name);self.app.processEvents();self.assertEqual(w.section,name)
            ai=w.stack.currentWidget();ai.products.setText("паста");ai.calculate();self.assertGreater(ai.table.rowCount(),0)
            ai.add_shopping();self.assertTrue(shopping_list())
            w.navigate("Покупки");pg=w.stack.currentWidget();pg.input.setText("яблоко");pg.add()
            self.assertTrue(any(x["name"]=="яблоко" for x in shopping_list()))
            w.open_recipe_details(db.get_recipe(1));d=w.stack.currentWidget();d.rate(5);self.assertEqual(db.get_recipe(1)["rating"],5)
            path=Path(self.temp.name)/"recipe.pdf"
            with patch("recipe_details_dialog.QFileDialog.getSaveFileName",return_value=(str(path),"PDF")):d.export_pdf()
            self.assertTrue(path.exists());self.assertTrue(path.read_bytes().startswith(b"%PDF"))
            self.assertTrue(history());self.assertTrue(db.image_for(db.get_recipe(1)).is_file())
        finally:w.close();self.app.processEvents()

if __name__=="__main__":unittest.main(verbosity=2)
