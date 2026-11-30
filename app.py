"""Utku Erekinci Kütüphanesi — Flask / Turso katalog.

Kitap kayıt işlemleri herkese açıktır; yazar, yayınevi ve kategoriler
sadece görüntülenir. URL'ye doğrudan POST gönderilse bile bu listeler değişmez.
FLASK_SECRET_KEY formların CSRF doğrulaması için Vercel'de sabit olmalıdır.
"""
from datetime import date
import os
import re
import secrets

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from veritabani import (DURUMLAR, SIRALAMALAR, baglan, katalog,
                        kategorileri_listele, kategori_var,
                        kitap, kitap_kaydet, isbn_kullaniliyor,
                        yazarlar, yayinevleri, rastgele_kitap)

app = Flask(__name__)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
if os.environ.get("VERCEL"):
    app.config["SESSION_COOKIE_SECURE"] = True
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)


def db_getir():
    if "db" not in g:
        g.db = baglan()
    return g.db


@app.teardown_appcontext
def db_kapat(hata=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.context_processor
def ortak_veriler():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return dict(csrf=session["csrf"])


@app.before_request
def csrf_kontrol():
    if request.method == "POST":
        expected = session.get("csrf", "")
        supplied = request.form.get("csrf", "")
        if not expected or not secrets.compare_digest(expected, supplied):
            abort(400, description="Güvenlik doğrulaması başarısız. Sayfayı yenileyip tekrar deneyin.")


def hata_geri_al(db, ex):
    app.logger.exception("Veritabanı işlemi başarısız")
    try:
        db.rollback()
    except Exception:
        pass  # Bazı libsql bağlantılarında rollback sağlanmayabilir.
    if isinstance(ex, ValueError):
        flash(str(ex), "error")
    else:
        flash("Kayıt işlemi tamamlanamadı. Vercel Logs bölümüne bakın.", "error")


@app.get("/")
def anasayfa():
    q = request.args.get("q", "").strip()
    kategori = request.args.get("kategori", "").strip()
    durum = request.args.get("durum", "").strip()
    sirala = request.args.get("sirala", "yeni")
    try:
        sayfa = int(request.args.get("sayfa", 1))
    except (TypeError, ValueError):
        sayfa = 1
    sayfa = max(1, min(sayfa, 100000))
    db = db_getir()
    kitaplar, filtre_sayisi, istatistik, sayfa, toplam_sayfa = katalog(
        db, q=q, kategori=kategori, durum=durum, sirala=sirala, sayfa=sayfa
    )
    kategori_kayitlari = kategorileri_listele(db)
    kategoriler = [r["KategoriAdi"] for r in kategori_kayitlari]
    return render_template(
        "index.html", kitaplar=kitaplar, yazarlar=yazarlar(db), yayinevleri=yayinevleri(db),
        istatistik=istatistik, filtre_sayisi=filtre_sayisi,
        kategoriler=kategoriler, kategori_kayitlari=kategori_kayitlari,
        siralama_secenekleri=SIRALAMALAR,
        q=q, kategori=kategori, durum=durum, sirala=sirala,
        sayfa=sayfa, toplam_sayfa=toplam_sayfa,
    )



@app.get("/bugun-ne-okusam")
def bugun_ne_okusam():
    """Herkese açık, veritabanını değiştirmeyen kitap önerisi."""
    db = db_getir()
    onceki = request.args.get("onceki", type=int)
    oneri = rastgele_kitap(db, haric_id=onceki)
    response = app.make_response(render_template("oner.html", kitap=oneri))
    # Rastgele sonucun tarayıcı/ara katman önbelleğinden dönmesini önler.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


def kitap_form_verisi(form, db):
    """Yalnızca izin verilen alanları alır; hatalı değeri formda korur."""
    kitap_adi = form.get("KitapAdi", "").strip()
    isbn = form.get("ISBN", "").strip().replace(" ", "")
    raf = form.get("RafKodu", "").strip()
    kategori = form.get("Kategori", "").strip()
    durum = form.get("Durum", "Mevcut").strip()
    yazar_adi = form.get("KitapYazarAdi", "").strip()
    hatalar = []
    if not kitap_adi or len(kitap_adi) > 200:
        hatalar.append("Kitap adı zorunlu ve en fazla 200 karakter olabilir.")
    if isbn and (len(isbn) > 25 or not re.fullmatch(r"[0-9Xx-]+", isbn)):
        hatalar.append("ISBN yalnızca rakam, X ve tire içerebilir (en fazla 25 karakter).")
    if len(raf) > 60 or len(yazar_adi) > 250:
        hatalar.append("Raf veya yazar görünen ad alanı çok uzun.")
    if not kategori_var(db, kategori):
        hatalar.append("Listeden kayıtlı bir kategori seçin.")
    if durum not in DURUMLAR:
        hatalar.append("Geçerli bir ödünç durumu seçin.")
    try:
        yil_yazisi = form.get("KitapBasimYili", "").strip()
        yil = int(yil_yazisi) if yil_yazisi else None
        fiyat_metin = form.get("Fiyat", "").strip()
        fiyat = int(fiyat_metin) if fiyat_metin else None
        yazar_id = int(form.get("YazarID", ""))
        yayinevi_yazisi = form.get("YayinEviID", "").strip()
        yayinevi_id = int(yayinevi_yazisi) if yayinevi_yazisi else None
        if yil is not None and not 1400 <= yil <= date.today().year + 1:
            hatalar.append("Basım yılı 1400 ile gelecek yıl arasında olmalıdır.")
        if fiyat is not None and not 0 <= fiyat <= 100000000:
            hatalar.append("Fiyat 0 ile 100 milyon TL arasında olmalıdır.")
        if yazar_id <= 0 or (yayinevi_id is not None and yayinevi_id <= 0):
            hatalar.append("Geçerli bir yazar/yayınevi seçin.")
    except (TypeError, ValueError):
        yil = fiyat = yazar_id = yayinevi_id = None
        hatalar.append("Yıl, fiyat, yazar ve yayınevi alanlarını kontrol edin.")
    return dict(KitapAdi=kitap_adi, ISBN=isbn or None, RafKodu=raf or None,
                Kategori=kategori, Durum=durum, KitapYazarAdi=yazar_adi,
                KitapBasimYili=yil, Fiyat=fiyat, YazarID=yazar_id,
                YayinEviID=yayinevi_id), hatalar


def form_goster(islem, degerler=None, kitap_id=None):
    db = db_getir()
    return render_template("kitap_form.html", islem=islem, kitap=degerler or {},
                           kitap_id=kitap_id, yazarlar=yazarlar(db), yayinevleri=yayinevleri(db),
                           kategoriler=kategorileri_listele(db), durumlar=DURUMLAR,
                           max_yil=date.today().year + 1)


@app.route("/kitap/ekle", methods=["GET", "POST"])
def kitap_ekle():
    if request.method == "GET":
        return form_goster("ekle", {"Durum": "Mevcut", "Kategori": "Belirtilmedi"})
    db = db_getir()
    veri, hatalar = kitap_form_verisi(request.form, db)
    if not hatalar and isbn_kullaniliyor(db, veri["ISBN"]):
        hatalar.append("Bu ISBN zaten kayıtlı.")
    if not hatalar:
        try:
            kitap_kaydet(db, veri)
            flash("Kitap başarıyla eklendi.", "success")
            return redirect(url_for("anasayfa"))
        except Exception as ex:
            hata_geri_al(db, ex)
    else:
        for hata in hatalar:
            flash(hata, "error")
    return form_goster("ekle", request.form)


@app.route("/kitap/<int:kitap_id>/duzenle", methods=["GET", "POST"])
def kitap_duzenle(kitap_id):
    db = db_getir()
    mevcut = kitap(db, kitap_id)
    if not mevcut:
        abort(404)
    if request.method == "GET":
        return form_goster("duzenle", mevcut, kitap_id)
    veri, hatalar = kitap_form_verisi(request.form, db)
    if not hatalar and isbn_kullaniliyor(db, veri["ISBN"], kitap_id):
        hatalar.append("Bu ISBN başka bir kitapta kullanılıyor.")
    if not hatalar:
        try:
            kitap_kaydet(db, veri, kitap_id)
            flash("Kitap bilgileri güncellendi.", "success")
            return redirect(url_for("anasayfa"))
        except Exception as ex:
            hata_geri_al(db, ex)
    else:
        for hata in hatalar:
            flash(hata, "error")
    return form_goster("duzenle", request.form, kitap_id)


@app.post("/kitap/<int:kitap_id>/durum")
def durum_degistir(kitap_id):
    db = db_getir()
    mevcut = kitap(db, kitap_id)
    if not mevcut:
        abort(404)
    yeni = "Ödünçte" if mevcut["Durum"] == "Mevcut" else "Mevcut"
    try:
        db.execute('UPDATE "Kitaplar" SET "Durum"=? WHERE "KitapID"=?', (yeni, kitap_id))
        db.commit()
        flash(f"Kitap durumu: {yeni}.", "success")
    except Exception as ex:
        hata_geri_al(db, ex)
    return redirect(url_for("anasayfa"))


@app.post("/kitap/<int:kitap_id>/sil")
def kitap_sil(kitap_id):
    db = db_getir()
    mevcut = kitap(db, kitap_id)
    if not mevcut:
        abort(404)
    try:
        db.execute('DELETE FROM "Kitaplar" WHERE "KitapID"=?', (kitap_id,))
        db.commit()
        flash(f"'{mevcut['KitapAdi']}' kaydı silindi.", "success")
    except Exception as ex:
        hata_geri_al(db, ex)
    return redirect(url_for("anasayfa"))


# Ekleme formlarının HTML'den kaldırılması yeterli değildir.
# Doğrudan HTTP POST istekleri de veritabanına yazmamalıdır.
@app.post("/kategori/ekle")
def kategori_kaydet():
    abort(403, description="Yeni kategori ekleme kapalıdır.")


@app.post("/kategori/<int:kategori_id>/aciklama")
def kategori_aciklamasi_kaydet(kategori_id):
    abort(403, description="Kategori açıklamaları yalnızca görüntülenebilir.")


@app.post("/yazar/ekle")
def yazar_kaydet():
    abort(403, description="Yeni yazar ekleme kapalıdır.")


@app.post("/yayinevi/ekle")
def yayinevi_kaydet():
    abort(403, description="Yeni yayınevi ekleme kapalıdır.")


if __name__ == "__main__":
    app.run(debug=not bool(os.environ.get("VERCEL")))
