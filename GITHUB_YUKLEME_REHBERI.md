# GitHub / Vercel'e geçiş — v3.3

1. Mevcut çalışan Turso veritabanının yedeğini alın. Son bilinen canlı veritabanı yerel örnekle aynı olmak zorunda değil.
2. Yerel ZIP'in `data/kutuphane_github_ornek.db` dosyasını inceleyin: 100 kitaplı yerel örnek burada.
3. Canlıya aktarım: önce `scripts/klasik_100_kayit.py turso`, sonra `scripts/ornek_75_metasini_doldur.py turso`.
4. `data/10_KITAP_SEN_DOLDUR.csv` dosyasındaki 10 kitabı siteden `Düzenle` ile kendiniz tamamlayın.
5. Bütün uygulama, `templates`, `static`, `data` ve `scripts` dosyalarını GitHub'a yükleyin. `.env`, `.venv` veya token'ı yüklemeyin.
6. Vercel Production'da Turso URL/token zaten tanımlı kalmalı. Yeni yayını açıp 100 kitap, arama, düzenleme ve kitap ekleme özelliklerini kontrol edin.

Tüm yeni 75 bibliyografik metadata alanı **örnek/temsili**; kaynakça için geçerli değildir.
