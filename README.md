# Utku Erekinci Kütüphanesi — BBY361 v3.3 (100 kitap, 75 temsili kayıt)

Bu pakette **100 kitap** vardır: önceki 15 özgün kitap kaydı korunmuştur; 85 klasik eser başlığı/yazarı eklenmiştir.
Bu 85 eserden **75'ine temsili örnek yayınevi, baskı yılı, fiyat, ISBN alanı, raf kodu ve ödünç durumu** atanmıştır.
**10 eserin** bu alanları kullanıcının manuel doldurması için bilerek boş bırakılmıştır.

**ÇOK ÖNEMLİ:** Bu 75 kaydın yayınevi / baskı yılı / fiyat / ISBN / raf / durum değerleri **DOĞRULANMIŞ BİBLİYOGRAFİK VERİ DEĞİLDİR.** Yalnızca ders demosu için hayalî örneklerdir.
`000` ile başlayan ISBN alanları **gerçek ISBN numarası değildir** ve kataloglama veya kaynak gösterme amacıyla kullanılmamalıdır. Eser adları ve yazarlar için kullanılan liste: https://en.wikipedia.org/wiki/100_Classic_Book_Collection

## Tam olarak ne güncellendi?

- `data/kutuphane_github_ornek.db`: Çalışır örnek yerel SQLite veritabanı (100 kitap, 75 temsili alanlı, 10 boş klasik).
- `data/75_KITAP_TEMSILI_BILGILER.csv`: 75 kaydın doldurulmuş değerleri.
- `data/10_KITAP_SEN_DOLDUR.csv`: Sizin manuel düzenlemeniz için bırakılan 10 kitap.
- `scripts/ornek_75_metasini_doldur.py`: Yerelde veya Turso'da, **yalnızca** `KlasikEserKaynaklari` ile izlenen ve metaverisi hâlâ boş olan 75 başlığı günceller. Diğer kayıtları ellemez.
- Önceki Flask uygulaması, arayüz, arama, CRUD, Turso desteği korunmuştur.

## Yerel çalıştırma

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

http://127.0.0.1:5000

## Canlı Turso / Vercel

**ZIP'i GitHub'a yüklemek, Turso'daki kayıtları otomatik değiştirmez.** Önce canlı veritabanını yedekleyin. Canlı Turso'yu 100'e çıkarmadıysanız:

```powershell
.\.venv\Scripts\python.exe scripts/klasik_100_kayit.py turso
```

Ardından 75 başlığın eksik örnek bilgilerini doldurmak için:

```powershell
.\.venv\Scripts\python.exe scripts/ornek_75_metasini_doldur.py turso
```

Her iki script de Turso bağlantı URL ve token'ını terminalde ister. **Token'ı GitHub'a göndermeyin.** İkinci script onay ister, mevcut elle düzenlenmiş veya eski 15 kaydı değiştirmez.

Kontrol için Turso SQL Console:

```sql
SELECT COUNT(*) FROM "Kitaplar";
SELECT COUNT(*) FROM "Kitaplar" WHERE "ISBN" LIKE '000%';
```

Yerel örnekte sonuçlar sırasıyla **100 ve 75**'tir. Canlıda eski 16. kaydınız veya önceden düzenlenmiş başka klasikler varsa sonuç farklı olabilir.

## Dosyalar

Tüm kod, veri, test, kontrol belgeleri GitHub'a yüklenebilir. `.env`, sanal ortam ve API token'ı yüklenmemelidir.
Not: Vercel sunucusundaki geçici SQLite yerine kalıcı Turso veritabanı kullanılır.
