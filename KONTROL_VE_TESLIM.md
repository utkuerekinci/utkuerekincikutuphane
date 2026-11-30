# Veri doğruluk ve teslim durumu — v3.3

- **100 kitap**: 15 mevcut + 85 klasik.
- **75 klasik**: yayınevi, yıl, fiyat, ISBN görünüm alanı, raf kodu, durum **temsili**.
- **10 klasik**: kullanıcı tamamlayacak; liste `data/10_KITAP_SEN_DOLDUR.csv`.
- **47 yazar, 5 yayınevi, 10 kategori**: yerel örnek veritabanında.
- `KlasikEserKaynaklari.KaynakKapsami` temsili değerleri açıkça işaretler.
- `000` ile başlayan 13 haneli değerler **ISBN değildir**; sadece benzersiz deneme verisidir.
- Canlı Turso yedeklenmeden demo alan doldurma scriptini çalıştırmayın.
- Kitap ekleme, listeleme, arama, düzenleme, silme ve ilişki kontrolleri: `python -m unittest discover -s tests -v`.
- Bu paketi GitHub'a koymak Vercel'deki Turso verisini kendiliğinden değiştirmez.
