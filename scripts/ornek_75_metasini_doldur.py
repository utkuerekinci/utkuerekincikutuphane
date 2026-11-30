#!/usr/bin/env python3
"""75 temsili örnek kitap alanını, yalnızca boş klasik kayıtlara ekler.
Canlı Turso'ya izinsiz bağlanmaz. 10 manuel kitap ve eski kitaplar korunur.
Kullanım: python scripts/ornek_75_metasini_doldur.py yerel|turso
"""
import csv
import getpass
import os
import sqlite3
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CSV_PATH=ROOT/'data'/'75_KITAP_TEMSILI_BILGILER.csv'
DB_PATH=ROOT/'data'/'kutuphane_github_ornek.db'


def fetch(db,sql,args=()):
    cur=db.execute(sql,tuple(args))
    keys=[c[0] for c in cur.description]
    return [dict(zip(keys,row)) for row in cur.fetchall()]


def connect(kind):
    if kind=='yerel':
        db=sqlite3.connect(str(DB_PATH))
        db.execute('PRAGMA foreign_keys=ON')
        return db
    if kind=='turso':
        import libsql
        url=(os.getenv('TURSO_DATABASE_URL') or input('Turso URL: ')).strip()
        token=(os.getenv('TURSO_AUTH_TOKEN') or getpass.getpass('Turso token: ')).strip()
        if not url.startswith('libsql://') or not token:
            raise RuntimeError('Turso URL veya token eksik.')
        return libsql.connect(database=url,auth_token=token)
    raise ValueError('Sadece yerel veya turso')


def doldur(db, dry_run=False):
    with CSV_PATH.open(encoding='utf-8-sig',newline='') as fh:
        items=list(csv.DictReader(fh))
    if len(items)!=75:
        raise RuntimeError('Tam olarak 75 örnek kayıt bekleniyor.')
    # Yalnızca klasik aktarma aracıyla kaynağı kayıt altına alınmış kitaplar.
    if not fetch(db, """SELECT name FROM sqlite_master
        WHERE type='table' AND name='KlasikEserKaynaklari' """):
        raise RuntimeError('Önce 100 klasik eser aktarılmalı; KlasikEserKaynaklari yok.')
    pubs={r['YayineviAdi']:r['YayineviID'] for r in fetch(db,
          'SELECT "YayineviAdi", "YayineviID" FROM "YayınEvleri"')}
    updated=0;existing=0;missing=0
    for r in items:
        found=fetch(db, """SELECT k."KitapID",k."KitapBasimYili",k."YayinEviID",k."ISBN"
            FROM "Kitaplar" k JOIN "KlasikEserKaynaklari" s ON s."KitapID"=k."KitapID"
            WHERE k."KitapAdi"=? AND k."KitapYazarAdi"=?""",(r['KitapAdi'],r['KitapYazarAdi']))
        if not found:
            missing+=1;continue
        if len(found)>1:
            raise RuntimeError(f'Cakisan kitap kaydi: {r["KitapAdi"]}')
        b=found[0]
        if b['KitapBasimYili'] is not None or b['YayinEviID'] is not None or b['ISBN']:
            existing+=1;continue  # manual values are never overwritten
        if r['KitapYayinevi'] not in pubs:
            raise RuntimeError(f'Yayınevi yok: {r["KitapYayinevi"]}')
        if dry_run: updated+=1;continue
        db.execute("""UPDATE "Kitaplar"
          SET "KitapBasimYili"=?,"KitapYayinevi"=?,"YayinEviID"=?,
              "Fiyat"=?,"ISBN"=?,"RafKodu"=?,"Durum"=?
          WHERE "KitapID"=? AND "ISBN" IS NULL AND "KitapBasimYili" IS NULL
            AND "YayinEviID" IS NULL""",
          (int(r['KitapBasimYili']),r['KitapYayinevi'],pubs[r['KitapYayinevi']],
           int(r['Fiyat']),r['ISBN'],r['RafKodu'],r['Durum'],b['KitapID']))
        db.execute("""UPDATE "KlasikEserKaynaklari" SET "KaynakKapsami"=? WHERE "KitapID"=?""",
          ('Başlık ve yazar kaynaklı; yayınevi/yıl/ISBN/fiyat/raf/durum TAMAMEN TEMSİLİ. ISBN geçersiz deneme kodudur.',b['KitapID']))
        db.commit()
        updated+=1
    return updated,existing,missing


def main(kind):
    db=connect(kind)
    try:
        before=fetch(db,'SELECT COUNT(*) AS n FROM "Kitaplar"')[0]['n']
        to_update,exist,missing=doldur(db,dry_run=True)
        print(f'Kitap: {before}; temsili veri yazılabilecek: {to_update}; daha önce doldurulan: {exist}; kaynakta bulunmayan: {missing}')
        if kind=='turso' and to_update:
            print('DİKKAT: CANLI VERİTABANINA TEMSİLİ ALANLAR YAZILACAK. Önce yedek alın.')
            if input('Onay için TEMSILI yazın: ').strip()!='TEMSILI':
                print('İptal.');return
        updated,exist,missing=doldur(db)
        print(f'Tamamlandı: {updated} güncellendi; {exist} mevcut bilgisi korundu; {missing} bulunamadı.')
        print('10 manuel kitap ve ilk 15 özgün kayıt bu araç tarafından değiştirilmez.')
    finally:db.close()

if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ('yerel','turso'):
        raise SystemExit('Kullanım: python scripts/ornek_75_metasini_doldur.py yerel|turso')
    main(sys.argv[1])
