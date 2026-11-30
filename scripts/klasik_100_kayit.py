#!/usr/bin/env python3
"""100 doğrulanabilir kitap başlığına kadar tamamla; canlı Turso'ya izinsiz dokunmaz.

Kullanım:
   python scripts/klasik_100_kayit.py yerel
   python scripts/klasik_100_kayit.py turso
Bu adım yalnızca ad/yazar ekler; temsili alanları doldurmak için ornek_75_metasini_doldur.py ayrıca çalıştırılır.
"""
import csv
import getpass
import os
import sqlite3
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
KAYNAK = 'https://en.wikipedia.org/wiki/100_Classic_Book_Collection'
DATA=ROOT/'data'/'dogrulanmis_klasikler.txt'
LOCAL=ROOT/'data'/'kutuphane_github_ornek.db'
TARGET=100


def rows(conn,sql,args=()):
    cur=conn.execute(sql,args)
    return [dict(zip([c[0] for c in cur.description],row)) for row in cur.fetchall()]


def get_connection(kind):
    if kind=='yerel':
        conn=sqlite3.connect(str(LOCAL))
        conn.execute('PRAGMA foreign_keys=ON')
        return conn
    if kind=='turso':
        try:
            import libsql
        except ImportError:
            raise RuntimeError('libsql yok; pip install -r requirements.txt çalıştırın')
        url=(os.environ.get('TURSO_DATABASE_URL') or input('Turso URL (libsql://...): ')).strip()
        token=(os.environ.get('TURSO_AUTH_TOKEN') or getpass.getpass('Turso erişim token: ')).strip()
        if not url.startswith('libsql://') or not token:
            raise RuntimeError('Turso URL/token geçersiz; işlem durduruldu.')
        return libsql.connect(database=url,auth_token=token)
    raise ValueError('Kullanım: python scripts/klasik_100_kayit.py yerel | turso')


def parse_catalog():
    parsed=[]
    for raw in DATA.read_text(encoding='utf-8').splitlines():
        if not raw.strip() or raw.startswith('#'): continue
        title,author=raw.split('|',1)
        parsed.append((title.strip(),author.strip()))
    if len(parsed)!=100 or len(set(parsed))!=100:
        raise ValueError('100 ayrı başlık/yazar kaydı bekleniyor.')
    return parsed


def split_author(name):
    # Kısaltmalar ve çok sözcüklü soyadlar için yalnızca gösterim amaçlı ayırım.
    bits=name.rsplit(' ',1)
    if len(bits)==1:return name,''
    return bits[0],bits[1]


def run(mode):
    books=parse_catalog()
    db=get_connection(mode)
    try:
        required=['Kitaplar','Yazarlar','YayınEvleri','Kategoriler']
        for t in required:
            if not rows(db,"SELECT name FROM sqlite_master WHERE type='table' AND name=?",(t,)):
                raise RuntimeError(f'Eksik tablo: {t}; işlem yapılmadı.')
        for name in ('KitapAdi','KitapBasimYili','KitapYazarAdi','KitapYayinevi','YazarID','YayinEviID','Fiyat','ISBN','Kategori','RafKodu','Durum'):
            names={r['name'] for r in rows(db,'PRAGMA table_info("Kitaplar")')}
            if name not in names: raise RuntimeError(f'Eksik Kitaplar sütunu: {name}')
        initial=rows(db,'SELECT COUNT(*) AS n FROM "Kitaplar"')[0]['n']
        missing=max(0,TARGET-initial)
        print(f'Mevcut kitap sayısı: {initial}; eklenecek en fazla: {missing}')
        if mode=='turso' and missing:
            print('ÖNEMLİ: Bu işlem CANLI Turso veritabanına yazacaktır. Önce Turso yedeği alın.')
            if input('Devam için EVET yazın: ').strip()!='EVET':
                print('İptal edildi.');return
        db.execute("""CREATE TABLE IF NOT EXISTS "KlasikEserKaynaklari" (
          "KitapID" INTEGER PRIMARY KEY,
          "KaynakURL" TEXT NOT NULL,
          "KaynakKapsami" TEXT NOT NULL,
          FOREIGN KEY ("KitapID") REFERENCES "Kitaplar"("KitapID"))""")
        db.commit()
        known={(r['KitapAdi'].strip().casefold(),(r['KitapYazarAdi'] or '').strip().casefold())
                for r in rows(db,'SELECT "KitapAdi", "KitapYazarAdi" FROM "Kitaplar"')}
        authors={((r['YazarAdi'] or '')+' '+(r['YazarSoyadi'] or '')).strip().casefold():r['YazarID']
                 for r in rows(db,'SELECT "YazarID","YazarAdi","YazarSoyadi" FROM "Yazarlar"')}
        added=0
        for title,author in books:
            if added>=missing:break
            key=(title.casefold(),author.casefold())
            if key in known:continue
            aid=authors.get(author.casefold())
            if not aid:
                first,last=split_author(author)
                db.execute('INSERT INTO "Yazarlar" ("YazarAdi","YazarSoyadi") VALUES (?,?)',(first,last))
                db.commit()
                aid=rows(db,'SELECT "YazarID" FROM "Yazarlar" WHERE "YazarAdi"=? AND "YazarSoyadi"=? ORDER BY "YazarID" DESC LIMIT 1',(first,last))[0]['YazarID']
                authors[author.casefold()]=aid
            # NULL = kaynağımız belirli bir kitap baskısının yılını/yayınevini sağlamıyor.
            db.execute("""INSERT INTO "Kitaplar"
                ("KitapAdi","KitapBasimYili","KitapYazarAdi","KitapYayinevi",
                 "YazarID","YayinEviID","Fiyat","ISBN","Kategori","RafKodu","Durum")
                VALUES (?,NULL,?,NULL,?,NULL,NULL,NULL,'Dünya Edebiyatı',NULL,'Belirtilmedi')""",
                (title,author,aid))
            db.commit()
            kid=rows(db,'SELECT "KitapID" FROM "Kitaplar" WHERE "KitapAdi"=? AND "YazarID"=? ORDER BY "KitapID" DESC LIMIT 1',(title,aid))[0]['KitapID']
            db.execute("""INSERT INTO "KlasikEserKaynaklari"
               ("KitapID","KaynakURL","KaynakKapsami") VALUES (?,?,?)""",
               (kid,KAYNAK,'Eser başlığı ve yazar; yayınevi, baskı yılı, ISBN doğrulanmadı'))
            db.commit()
            known.add(key);added+=1
        count=rows(db,'SELECT COUNT(*) AS n FROM "Kitaplar"')[0]['n']
        print(f'İŞLEM BİTTİ: {added} kayıt eklendi; toplam {count} kitap.')
        if mode=='yerel':
            errors=rows(db,'PRAGMA foreign_key_check')
            if errors:raise RuntimeError(f'Yabancı anahtar hataları: {errors}')
        if count<TARGET:print('UYARI: Sayı 100 altındaysa kaynak listesiyle çakışan kayıtlar vardır; mevcut verileri silmeyin.')
        print('Sonraki adım: python scripts/ornek_75_metasini_doldur.py '+mode)
    finally:
        db.close()

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Kullanım: python scripts/klasik_100_kayit.py yerel | turso')
    run(sys.argv[1])
