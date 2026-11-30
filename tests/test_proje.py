"""Gerçek Turso'ya dokunmayan yerel testler: python -m unittest discover -s tests -v"""
import csv
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from veritabani import katalog,rastgele_kitap,tek,kitap_kaydet
from scripts.katalog_100_tamamla import is_valid_isbn,edition_year,pick_edition,db_check


class TestProject(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(ROOT/'data/kutuphane_github_ornek.db')
        self.conn.execute('PRAGMA foreign_keys=ON')

    def tearDown(self):self.conn.close()

    def test_tables(self):
        db_check(self.conn)
        self.assertEqual(100,tek(self.conn,'SELECT COUNT(*) AS n FROM "Kitaplar"')['n'])
        self.assertEqual([],list(self.conn.execute('PRAGMA foreign_key_check')))

    def test_join_real_related_tables(self):
        books,_,_,_,_=katalog(self.conn, q='Orwell')
        self.assertTrue(any(b['GorunenYazar']=='George Orwell' for b in books))
        classics,_,_,_,_=katalog(self.conn, q='Little Women')
        self.assertTrue(any(c['GorunenYazar']=='Louisa May Alcott' for c in classics))
        # Little Women, manuel doldurulacak on eser arasındadır.
        self.assertIsNone(classics[0]['KitapBasimYili'])
        self.assertIsNone(classics[0]['YayinEviID'])
        books,_,_,_,_=katalog(self.conn, q='Gökyüzü Mavi Kaldı')
        self.assertIn('&',books[0]['GorunenYazar'])
        self.assertEqual('Yapı Kredi Yayınları',books[0]['GorunenYayinevi'])

    def test_crud_on_copy(self):
        # Veritabanı dosyasını değil, SQLite bellekteki bir kopyayı günceller.
        memory=sqlite3.connect(':memory:')
        self.conn.backup(memory)
        try:
            aid=memory.execute('SELECT YazarID FROM "Yazarlar" LIMIT 1').fetchone()[0]
            pid=memory.execute('SELECT YayineviID FROM "YayınEvleri" LIMIT 1').fetchone()[0]
            payload=dict(KitapAdi='TEST KAYDI',KitapBasimYili=2024,
                         YazarID=aid,YayinEviID=pid,KitapYazarAdi='',Fiyat=None,
                         ISBN=None,Kategori='Belirtilmedi',RafKodu=None,Durum='Belirtilmedi')
            kitap_kaydet(memory,payload)
            record=tek(memory,'SELECT KitapID, Fiyat FROM "Kitaplar" WHERE KitapAdi=?',('TEST KAYDI',))
            self.assertIsNone(record['Fiyat'])
            payload['KitapAdi']='GÜNCELLENDİ';kitap_kaydet(memory,payload,record['KitapID'])
            self.assertEqual(1,len(katalog(memory,q='GÜNCELLENDİ')[0]))
            memory.execute('DELETE FROM "Kitaplar" WHERE "KitapID"=?',(record['KitapID'],));memory.commit()
            self.assertEqual(100,tek(memory,'SELECT COUNT(*) AS n FROM Kitaplar')['n'])
        finally:memory.close()

    def test_optional_edition_fields_can_be_edited(self):
        """Klasiklerin bilinmeyen baskı yılı/yayınevi düzenlenebilir olmalı."""
        memory=sqlite3.connect(':memory:')
        self.conn.backup(memory)
        try:
            example=tek(memory,'SELECT * FROM "Kitaplar" WHERE "KitapAdi"=?',('Little Women',))
            self.assertIsNone(example['YayinEviID'])
            payload={key:example[key] for key in ('KitapAdi','KitapBasimYili','YazarID','YayinEviID','KitapYazarAdi','Fiyat','ISBN','Kategori','RafKodu','Durum')}
            payload['KitapAdi']='Little Women (düzenlendi)'
            kitap_kaydet(memory,payload,example['KitapID'])
            actual=tek(memory,'SELECT * FROM "Kitaplar" WHERE "KitapID"=?',(example['KitapID'],))
            self.assertEqual('Little Women (düzenlendi)',actual['KitapAdi'])
            self.assertIsNone(actual['KitapBasimYili'])
            self.assertIsNone(actual['YayinEviID'])
        finally:memory.close()

    def test_search_safe(self):
        katalog(self.conn,q="'; DROP TABLE Kitaplar;--",sirala='bad')
        self.assertEqual(100,tek(self.conn,'SELECT COUNT(*) AS n FROM Kitaplar')['n'])

    def test_75_demo_10_manual(self):
        self.assertEqual(75, self.conn.execute('SELECT COUNT(*) FROM "Kitaplar" WHERE "KitapID">15 AND "ISBN" IS NOT NULL').fetchone()[0])
        self.assertEqual(10, self.conn.execute('SELECT COUNT(*) FROM "Kitaplar" WHERE "KitapID">15 AND "ISBN" IS NULL').fetchone()[0])
        sample=self.conn.execute('SELECT "ISBN","KitapBasimYili","YayinEviID" FROM "Kitaplar" WHERE "KitapID"=17').fetchone()
        self.assertTrue(sample[0].startswith('000'))
        self.assertIsNotNone(sample[1])
        self.assertIsNotNone(sample[2])

    def test_random(self):self.assertIsNotNone(rastgele_kitap(self.conn))

    def test_edition_only_verified_fields(self):
        fixture={'title':'Edition Test','publishers':['True Publisher'],'publish_date':'2007',
                 'isbn_13':['9780306406157']}
        with patch('scripts.katalog_100_tamamla.get_json',return_value=fixture):
            e=pick_edition({'edition_key':['OL999M']},wait=False)
        self.assertEqual('True Publisher',e['Yayinevi'])
        self.assertEqual(2007,e['BasimYili'])
        self.assertTrue(is_valid_isbn(e['ISBN']))
        self.assertIsNone(edition_year({'publish_date':'tarihi yok'}))
        self.assertFalse(is_valid_isbn('9780306406158'))

if __name__=='__main__':unittest.main()
