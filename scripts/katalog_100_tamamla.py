"""BBY361 — Open Library kaynaklı bibliyografik kayıtları güvenli aktar.

KULLANIM:
    python scripts/katalog_100_tamamla.py hazirla
    # data/acik_katalog_onizleme.csv gözden geçir; 'Dahil' sütunu HAYIR olabilir
    python scripts/katalog_100_tamamla.py uygula
    python scripts/katalog_100_tamamla.py yedekle

Tüm kayıtlar Open Library'deki belirli bir EDITION nesnesinin kitap adı,
yayınevi ve yayın yılından türetilir. BİLİNMEYEN fiyat, raf veya ödünç durumu uydurulmaz.
Düzenli yüksek hacimli Open Library kullanımında önce lisans, API politikası ve
kullanım sıklığı kontrol edilmeli; bu betik tek seferlik öğrenci denemesi içindir.
"""
import csv
import getpass
import json
import re
import sqlite3
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

KOK = Path(__file__).resolve().parents[1]
DATA = KOK / "data"
CSV = DATA / "acik_katalog_onizleme.csv"
TARGET = 100
OL = "https://openlibrary.org"
# Çoğunluğu edebi eser yazarı olan, farklı dönemlerden kaynak tarama başlangıç listesi.
# Arama sonuçları kontrolsüzce içe alınmaz; yalnız seçilen edisyonların metaverisi kullanılır.
AUTHORS = [
    "Jane Austen", "Charles Dickens", "Mark Twain", "Jules Verne",
    "Agatha Christie", "Arthur Conan Doyle", "Oscar Wilde", "Virginia Woolf",
    "Jack London", "Victor Hugo", "Leo Tolstoy", "Franz Kafka", "George Orwell",
    "Stefan Zweig", "H. G. Wells", "Mary Shelley", "Herman Melville",
    "Alexandre Dumas", "Edgar Allan Poe", "Ernest Hemingway", "John Steinbeck",
    "Louisa May Alcott", "Edith Wharton", "Robert Louis Stevenson", "Émile Zola"
]
FIELDS = ["Dahil", "KitapAdi", "Yazar", "Yayinevi", "BasimYili",
          "ISBN", "Kategori", "Durum", "Fiyat", "RafKodu", "KaynakURL", "EserURL"]


def normalize(s):
    s = unicodedata.normalize('NFKD', str(s or '')).casefold()
    return ''.join(c for c in s if not unicodedata.combining(c) and c.isalnum())


def is_valid_isbn(s):
    s = re.sub(r'[- ]', '', str(s or '')).upper()
    if len(s) == 10 and re.fullmatch(r'\d{9}[\dX]', s):
        return sum((10-i)*(10 if v=='X' else int(v)) for i,v in enumerate(s)) % 11 == 0
    if len(s) == 13 and s.isdigit():
        return (sum(int(v)*(1 if i%2==0 else 3) for i,v in enumerate(s)))%10 == 0
    return False


def get_json(url, retries=2):
    req = Request(url, headers={"User-Agent": "UtkuErekinciLibrary-BBY361/1.0 (one-time-education-catalog)",
                                "Accept": "application/json"})
    for i in range(retries + 1):
        try:
            with urlopen(req, timeout=18) as response:
                return json.load(response)
        except (HTTPError, URLError, TimeoutError, ValueError) as ex:
            if i == retries: raise RuntimeError(f'Open Library isteği başarısız: {url} — {ex}') from ex
            time.sleep(3*(i+1))


def edition_year(edition):
    raw = str(edition.get('publish_date') or '')
    match = re.search(r'(?<!\d)(1[4-9]\d{2}|20\d{2})(?!\d)', raw)
    if not match: return None
    y = int(match.group(1))
    return y if 1400 <= y <= date.today().year else None


def pick_edition(doc, wait=True):
    """Edisyon kaydından aynı kitap için ad/yayınevi/yıl/ISBN seç."""
    keys = doc.get('edition_key') or []
    for key in keys[:4]:
        if not re.fullmatch(r'OL\d+M', str(key)): continue
        try:
            if wait: time.sleep(1.1)
            book = get_json(f'{OL}/books/{key}.json')
        except RuntimeError:
            continue
        pubs = book.get('publishers') or []
        publisher = next((str(p).strip() for p in pubs if isinstance(p, str) and p.strip()), '')
        y = edition_year(book)
        title = str(book.get('title') or doc.get('title') or '').strip()
        if not (publisher and y and 3 <= len(title) <= 200):
            continue
        isbn = next((str(s).strip() for s in (book.get('isbn_13') or [])
                    if is_valid_isbn(s)), '')
        if not isbn:
            isbn = next((str(s).strip() for s in (book.get('isbn_10') or [])
                         if is_valid_isbn(s)), '')
        return dict(KitapAdi=title, Yayinevi=publisher, BasimYili=y,
                    ISBN=isbn, KaynakURL=f'{OL}/books/{key}')
    return None


def build_preview():
    DATA.mkdir(parents=True,exist_ok=True)
    results, seen = [], set()
    failed=[]
    for author in AUTHORS:
        params = urlencode({"author": author, "fields": "key,title,author_name,edition_key,first_publish_year",
                            "limit": 45})
        try:
            data = get_json(f'{OL}/search.json?{params}')
        except RuntimeError as ex:
            failed.append(f'{author}: {ex}'); continue
        n_author = 0
        for doc in data.get('docs', []):
            names = doc.get('author_name') or []
            # Arama motorunun konuyla ilişkili ama farklı yazarlı sonuçlarını alma.
            if not any(normalize(author) == normalize(n) for n in names): continue
            work_key=str(doc.get('key') or '')
            if not re.search(r'OL\d+W',work_key): continue
            if n_author >= 10: break
            proposed = pick_edition(doc)
            if not proposed: continue
            title_key=(normalize(proposed['KitapAdi']),normalize(author))
            if title_key in seen: continue
            seen.add(title_key)
            proposed.update(Dahil='EVET', Yazar=author, Kategori='Belirtilmedi',
                            Durum='Belirtilmedi', Fiyat='', RafKodu='',
                            EserURL=f'{OL}{work_key if work_key.startswith("/") else "/works/"+work_key}')
            results.append(proposed);n_author += 1
            if len(results) >= 150: break
        print(f'{author}: {n_author} kaynaklı kitap bulundu (toplam {len(results)})')
        if len(results) >= 150: break
        time.sleep(1.1)
    if not results: raise RuntimeError('Kaynaklardan uygun edisyon metaverisi alınamadı; veri uydurulmadı.')
    with CSV.open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=FIELDS);writer.writeheader();writer.writerows(results)
    print(f'\nÖnizleme hazır: {CSV}\n{len(results)} adet edisyon bilgisi; CSV içindeki Dahil=HAYIR satırları atlanır.')
    if len(results) < 90:
        print('UYARI: 100 kayda ulaşmak için yeterli onaylı aday bulunmayabilir. Kaynaklar tek tek incelenmeli.')
    if failed:print('Erişilemeyen yazar sorguları:',*failed,sep='\n- ')


def connect():
    try:import libsql
    except ImportError as e: raise RuntimeError('libsql eksik. Önce pip install -r requirements.txt') from e
    print('Turso bağlantı bilgilerini panelden al. Token terminalde görünmez ve dosyaya kaydedilmez.')
    url=input('TURSO_DATABASE_URL (libsql://...): ').strip()
    token=getpass.getpass('TURSO_AUTH_TOKEN: ').strip()
    if not url.startswith('libsql://') or not token:
        raise ValueError('Geçerli libsql:// URL ve token gerekli.')
    return libsql.connect(database=url,auth_token=token)


def allrows(cursor):
    return [dict(zip([c[0] for c in cursor.description],row)) for row in cursor.fetchall()]


def one(db, sql, args=()):
    r=allrows(db.execute(sql,tuple(args)))
    return r[0] if r else None


def db_check(db):
    required={
        'Kitaplar': {'KitapID','KitapAdi','YazarID','YayinEviID','KitapBasimYili','Fiyat','ISBN','RafKodu','Kategori','Durum'},
        'Yazarlar': {'YazarID','YazarAdi','YazarSoyadi','YazarDT','YazarOT'},
        'YayınEvleri': {'YayineviID','YayineviAdi','YayineviKY','YayineviURL','YayineviSehir'},
        'Kategoriler': {'KategoriID','KategoriAdi','Aciklama'},
    }
    for table, columns in required.items():
        have={r['name'] for r in allrows(db.execute(f'PRAGMA table_info("{table}")'))}
        if not columns.issubset(have):raise RuntimeError(f'{table} tablosunda eksikler: {columns-have}')
    fks=allrows(db.execute('PRAGMA foreign_key_list("Kitaplar")'))
    if not {'Yazarlar','YayınEvleri'}.issubset({r['table'] for r in fks}):
        raise RuntimeError('Kitaplar yabancı anahtar ilişkileri beklenen gibi değil; aktarımı durdurdum.')


def split_author(name):
    parts=name.rsplit(' ',1)
    return (parts[0],parts[1]) if len(parts)==2 else (name,'')


def import_to_cloud():
    if not CSV.exists():raise FileNotFoundError(f'Önce hazirla çalıştır: {CSV}')
    with CSV.open('r',encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not set(FIELDS).issubset(reader.fieldnames or []):raise ValueError('CSV sütunları eksik.')
        records=[row for row in reader if row['Dahil'].strip().casefold() in ('evet','yes','1')]
    if not records:raise ValueError('Onaylanmış kayıt bulunmuyor.')
    db=connect()
    try:
        db_check(db)
        current=int(one(db,'SELECT COUNT(*) AS n FROM "Kitaplar"')['n'])
        print(f'Turso kayıt sayısı: {current}. Hedef: {TARGET}. Onaylı kaynak adayı: {len(records)}.')
        missing=max(0,TARGET-current)
        if not missing:
            print('Zaten yaklaşık 100 veya üstü kayıt var. Hiçbir şey eklenmedi.');return
        print(f'En fazla {missing} kayıt eklenecek; eski kitaplar korunacak. Önce Turso yedeği al.')
        if input('Onaylamak için TAM OLARAK 100 KITAP yaz: ').strip()!='100 KITAP':
            print('İptal edildi.');return
        # Kaynak linki, gelecekte kayıtların hangi edisyon verisinden geldiğini izlemek için.
        db.execute('''CREATE TABLE IF NOT EXISTS "KitapKaynaklari" (
              "KitapID" INTEGER PRIMARY KEY,
              "EdisyonURL" TEXT NOT NULL UNIQUE,
              "EserURL" TEXT,
              "KaynakAdi" TEXT NOT NULL DEFAULT 'Open Library',
              "AktarimTarihi" TEXT NOT NULL,
              FOREIGN KEY ("KitapID") REFERENCES "Kitaplar"("KitapID")
        )''')
        db.commit()
        authors=allrows(db.execute('SELECT "YazarID","YazarAdi","YazarSoyadi" FROM "Yazarlar"'))
        publishers=allrows(db.execute('SELECT "YayineviID","YayineviAdi" FROM "YayınEvleri"'))
        author_lookup={normalize((a['YazarAdi'] or '')+' '+(a['YazarSoyadi'] or '')):a['YazarID'] for a in authors}
        pub_lookup={normalize(p['YayineviAdi']):p['YayineviID'] for p in publishers}
        added=0;skipped=0
        for row in records:
            if added>=missing:break
            title=row['KitapAdi'].strip();author=row['Yazar'].strip();pub=row['Yayinevi'].strip()
            source=row['KaynakURL'].strip();isbn=row['ISBN'].strip() or None
            if not (title and author and pub and source.startswith(f'{OL}/books/')):
                skipped+=1;continue
            try:year=int(row['BasimYili'])
            except ValueError:skipped+=1;continue
            if not (1400<=year<=date.today().year) or (isbn and not is_valid_isbn(isbn)):
                skipped+=1;continue
            if one(db,'SELECT "KitapID" FROM "KitapKaynaklari" WHERE "EdisyonURL"=?',(source,)):
                skipped+=1;continue
            if isbn and one(db,'SELECT "KitapID" FROM "Kitaplar" WHERE "ISBN"=?',(isbn,)):
                skipped+=1;continue
            akey=normalize(author)
            aid=author_lookup.get(akey)
            if not aid:
                first,last=split_author(author)
                existing=one(db,'SELECT "YazarID" FROM "Yazarlar" WHERE "YazarAdi"=? AND "YazarSoyadi"=?',(first,last))
                if existing:aid=existing['YazarID']
                else:
                    db.execute('INSERT INTO "Yazarlar"("YazarAdi","YazarSoyadi") VALUES(?,?)',(first,last))
                    db.commit()
                    aid=one(db,'SELECT "YazarID" FROM "Yazarlar" WHERE "YazarAdi"=? AND "YazarSoyadi"=? ORDER BY "YazarID" DESC LIMIT 1',(first,last))['YazarID']
                author_lookup[akey]=aid
            pkey=normalize(pub)
            pid=pub_lookup.get(pkey)
            if not pid:
                existing=one(db,'SELECT "YayineviID" FROM "YayınEvleri" WHERE "YayineviAdi"=?',(pub,))
                if existing:pid=existing['YayineviID']
                else:
                    db.execute('INSERT INTO "YayınEvleri"("YayineviAdi") VALUES(?)',(pub,))
                    db.commit()
                    pid=one(db,'SELECT "YayineviID" FROM "YayınEvleri" WHERE "YayineviAdi"=? ORDER BY "YayineviID" DESC LIMIT 1',(pub,))['YayineviID']
                pub_lookup[pkey]=pid
            if one(db,'SELECT "KitapID" FROM "Kitaplar" WHERE "KitapAdi"=? AND "YazarID"=?',(title,aid)):
                skipped+=1;continue
            cat=row['Kategori'].strip() or 'Belirtilmedi'
            if not one(db,'SELECT "KategoriID" FROM "Kategoriler" WHERE "KategoriAdi"=?',(cat,)):
                cat='Belirtilmedi'
            # Bilinmeyen bilgileri uydurma: Fiyat, RafKodu -> NULL; Durum -> Belirtilmedi
            db.execute('''INSERT INTO "Kitaplar"
               ("KitapAdi","KitapBasimYili","KitapYazarAdi","KitapYayinevi",
                "YazarID","YayinEviID","Fiyat","ISBN","Kategori","RafKodu","Durum")
               VALUES (?,?,?,?,?,?,NULL,?,?,NULL,'Belirtilmedi')''',
               (title,year,author,pub,aid,pid,isbn,cat))
            db.commit()
            kid=one(db,'SELECT "KitapID" FROM "Kitaplar" WHERE "KitapAdi"=? AND "YazarID"=? ORDER BY "KitapID" DESC LIMIT 1',(title,aid))['KitapID']
            db.execute('''INSERT INTO "KitapKaynaklari"
               ("KitapID","EdisyonURL","EserURL","KaynakAdi","AktarimTarihi") VALUES (?,?,?,?,?)''',
               (kid,source,row['EserURL'].strip(),'Open Library',date.today().isoformat()))
            db.commit()
            added+=1
            if added%10==0:print(f'{added} yeni kitap eklendi.')
        total=int(one(db,'SELECT COUNT(*) AS n FROM "Kitaplar"')['n'])
        print(f'BİTTİ: {added} yeni kitap eklendi, {skipped} kayıt atlandı. Toplam: {total}.')
        if total<TARGET:
            print('HEDEF YAKALANMADI. Daha fazla kaynak adayı hazırlayıp eksik sayıyı tamamla; yanlış veri ekleme.')
    finally:
        db.close()


def export_public_snapshot():
    """Turso'dan veri şemasıyla yerel SQLite örneği çıkar. Gizli anahtarları dışa aktarmaz."""
    db=connect()
    target=DATA/'kutuphane_github_ornek.db'
    temp=DATA/'kutuphane_github_yeni.db'
    if temp.exists():raise FileExistsError(f'Önce eski geçici dosyayı incele: {temp}')
    try:
        db_check(db)
        DATA.mkdir(exist_ok=True)
        local=sqlite3.connect(temp)
        try:
            local.execute('PRAGMA foreign_keys=OFF')
            local.executescript('''
              CREATE TABLE "Yazarlar" ("YazarID" INTEGER PRIMARY KEY, "YazarAdi" TEXT,"YazarSoyadi" TEXT,"YazarDT" TEXT,"YazarOT" TEXT);
              CREATE TABLE "YayınEvleri" ("YayineviID" INTEGER PRIMARY KEY,"YayineviAdi" TEXT,"YayineviKY" INTEGER,"YayineviURL" TEXT,"YayineviSehir" TEXT);
              CREATE TABLE "Kategoriler" ("KategoriID" INTEGER PRIMARY KEY,"KategoriAdi" TEXT UNIQUE,"Aciklama" TEXT);
              CREATE TABLE "Kitaplar" ("KitapID" INTEGER PRIMARY KEY,"KitapAdi" TEXT,"KitapBasimYili" INTEGER,"KitapYazarAdi" TEXT,"KitapYayinevi" TEXT,"YazarID" INTEGER,"YayinEviID" INTEGER,"Fiyat" INTEGER,"ISBN" TEXT,"RafKodu" TEXT,"Kategori" TEXT,"Durum" TEXT,
               FOREIGN KEY ("YazarID") REFERENCES "Yazarlar"("YazarID"),
               FOREIGN KEY ("YayinEviID") REFERENCES "YayınEvleri"("YayineviID"));
              CREATE UNIQUE INDEX idx_kitaplar_isbn ON "Kitaplar"("ISBN") WHERE "ISBN" IS NOT NULL AND "ISBN" <> '';
            ''')
            tables={
               'Yazarlar': ['YazarID','YazarAdi','YazarSoyadi','YazarDT','YazarOT'],
               'YayınEvleri':['YayineviID','YayineviAdi','YayineviKY','YayineviURL','YayineviSehir'],
               'Kategoriler':['KategoriID','KategoriAdi','Aciklama'],
               'Kitaplar':['KitapID','KitapAdi','KitapBasimYili','KitapYazarAdi','KitapYayinevi','YazarID','YayinEviID','Fiyat','ISBN','RafKodu','Kategori','Durum'],
            }
            for table, cols in tables.items():
                names=','.join('"'+x+'"' for x in cols)
                rows=allrows(db.execute(f'SELECT {names} FROM "{table}"'))
                local.executemany(f'INSERT INTO "{table}"({names}) VALUES('+','.join('?' for _ in cols)+')',
                                  ([r[c] for c in cols] for r in rows))
                print(f'Yerel örneğe aktarıldı: {table} = {len(rows)}')
            exists=one(db,'''SELECT name FROM sqlite_master WHERE type='table' AND name='KitapKaynaklari' ''')
            if exists:
                local.execute('''CREATE TABLE "KitapKaynaklari" ("KitapID" INTEGER PRIMARY KEY, "EdisyonURL" TEXT UNIQUE,
                     "EserURL" TEXT, "KaynakAdi" TEXT, "AktarimTarihi" TEXT,
                      FOREIGN KEY ("KitapID") REFERENCES "Kitaplar"("KitapID"))''')
                src_cols=['KitapID','EdisyonURL','EserURL','KaynakAdi','AktarimTarihi']
                source=allrows(db.execute('SELECT '+','.join('"'+x+'"' for x in src_cols)+' FROM "KitapKaynaklari"'))
                local.executemany('INSERT INTO "KitapKaynaklari" VALUES(?,?,?,?,?)',
                                  ([r[c] for c in src_cols] for r in source))
            local.commit()
            local.execute('PRAGMA foreign_keys=ON')
            bad=list(local.execute('PRAGMA foreign_key_check'))
            if bad:raise ValueError(f'Yedekte yabancı anahtar hatası: {bad}')
            print('Güncel veritabanı dosyası başarıyla doğrulandı.')
        finally:local.close()
        if target.exists():
            import shutil
            backup=DATA/('kutuphane_github_onceki_'+date.today().strftime('%Y%m%d')+'.db')
            if backup.exists():
                raise FileExistsError(f'Aynı adlı eski yedek var, yeni veritabanı {temp} konumunda kaldı: {backup}')
            shutil.copy2(target,backup)
        temp.replace(target)
        print('GitHub için güncel SQLite dosyası:',target)
    finally:db.close()


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ('hazirla','uygula','yedekle'):
        print(__doc__);raise SystemExit(2)
    {'hazirla': build_preview, 'uygula': import_to_cloud,'yedekle':export_public_snapshot}[sys.argv[1]]()

if __name__=='__main__':
    main()
