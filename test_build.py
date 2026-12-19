"""python test_build.py  (pytest gerekmez)"""
from datetime import datetime, timezone

import build

NOW = datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc)

RSS = b"""<rss><channel><item><title>Merkez Bankasi faizi sabit tuttu</title><link>http://a/1</link>
<description>&lt;p&gt;Merkez Bankasi politika faizini yuzde 38'de sabit tuttu. Karar piyasalarda olumlu karsilandi.&lt;/p&gt;</description>
<pubDate>Fri, 18 Dec 2026 05:00:00 +0300</pubDate></item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Test</title><link href="http://b/2"/>
<summary>Ozet</summary><updated>2026-12-18T04:00:00Z</updated></entry></feed>"""
GN = b"""<rss><channel><item><title>Trabzonspor galibiyet aldi - Fanatik</title><link>http://g/3</link>
<description>&lt;a&gt;x&lt;/a&gt;</description><pubDate>Fri, 18 Dec 2026 05:00:00 GMT</pubDate></item></channel></rss>"""


def test_low():
    assert build.low("IŞIK İLE") == "ışık ile"


def test_parse():
    r = build.parse_feed(RSS, dict(name="X", url="http://x"), NOW)
    assert r[0]["title"].startswith("Merkez") and "<" not in r[0]["desc"] and r[0]["ts"].astimezone(timezone.utc).hour == 2
    assert build.parse_feed(ATOM, dict(name="Y", url="http://y"), NOW)[0]["link"] == "http://b/2"
    g = build.parse_feed(GN, dict(name="Google", url="https://news.google.com/rss"), NOW)[0]
    assert g["src"] == "Fanatik" and g["title"] == "Trabzonspor galibiyet aldi" and g["desc"] == ""


def mk(t):
    return dict(title=t, ts=NOW)


def test_cluster():
    a = mk("Merkez Bankası politika faizini yüzde 38'de sabit tuttu")
    b = mk("Merkez Bankası faiz kararını açıkladı: politika faizi sabit")
    c = mk("Trabzonspor deplasmanda kazandı")
    assert sorted(len(x["items"]) for x in build.cluster([a, b, c])) == [1, 2]


def test_cluster_topic_name():
    skip = build.stems("Trabzonspor")
    a = mk("Papara ile Trabzonspor arasındaki sponsorluk sözleşmesi karşılıklı mutabakatla sona erdi")
    b = mk("Trabzonspor'da Papara dönemi sona erdi: sponsorluk anlaşması feshedildi")
    c = mk("Trabzonspor, sahasında Galatasaray MCT Technic'i mağlup etti")
    d = mk("Trabzonspor Galatasaray derbisi öncesi kadro belli oldu")
    assert sorted(len(x["items"]) for x in build.cluster([a, b, c, d], skip)) == [1, 1, 2]


def test_image():
    x = b"""<rss xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>A</title><link>http://a/1</link><media:content url="http://cdn/x.jpg" medium="image"/></item>
<item><title>B</title><link>http://a/2</link><description>&lt;img src="//cdn/y.png"&gt; metin</description></item>
<item><title>C</title><link>http://a/3</link><enclosure url="http://cdn/v.mp4" type="video/mp4"/></item>
</channel></rss>"""
    r = build.parse_feed(x, dict(name="X", url="http://x"), NOW)
    assert [i["img"] for i in r] == ["https://cdn/x.jpg", "https://cdn/y.png", ""]


def test_article_text():
    ld = '<script type="application/ld+json">{"articleBody":"' + ("Birinci cümle burada. " * 30) + 'Ünlü \\u00fc harfi."}</script>'
    assert build.article_text(ld).endswith("Ünlü ü harfi.")
    p = "<nav><p>" + "Menü " * 30 + "</p></nav><article><p>" + "Haber metni cümlesi burada yer alıyor. " * 3 + "</p><p>Tüm hakları saklıdır. " + "x" * 80 + "</p></article>"
    out = build.article_text(p)
    assert "Haber metni" in out and "Menü" not in out and "hakları" not in out


def test_parse_json():
    assert build.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert build.parse_json('Tamam: {"a": [1]} bitti') == {"a": [1]}


def test_ai_cluster(monkeypatch=None):
    items = [mk("a"), mk("b"), mk("c"), mk("d")]
    for it, s in zip(items, "ABCD"):
        it["src"] = s
    orig = build.gemini
    try:
        build.gemini = lambda p, c: {"gruplar": [[0, 1], [1, 2], [9], "x"]}  # 1 iki grupta, 9 geçersiz
        cl = build.ai_cluster(items, {})
        assert sorted(len(c["items"]) for c in cl) == [1, 1, 2]  # (0,1) (2) (3)
        build.gemini = lambda p, c: None
        assert build.ai_cluster(items, {}) is None
        build.gemini = lambda p, c: {"haberler": [{"id": "0", "baslik": " B ", "ana_nokta": "N", "ozet": "Ö", "detaylar": ["x", "", "y"], "yeterli": False}, {"id": "zz"}]}
        r = build.ai_summarize([dict(id=0, heads=[("A", "t")], texts=[])], {})
        assert r == {0: dict(baslik="B", ana_nokta="N", ozet="Ö", detaylar=["x", "y"], yeterli=False)}
    finally:
        build.gemini = orig


def test_bing_and_junk():
    x = """<rss xmlns:News="https://www.bing.com/news/search?q=x"><channel><item><title>Haber</title>
<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;url=https%3a%2f%2fwww.sabah.com.tr%2fspor%2fhaber-1&amp;c=1</link>
<description>Açıklama metni burada yer alıyor ve yeterince uzun bir cümle.</description><News:Source>Sabah</News:Source><News:Image>http://img/x.jpg</News:Image>
<pubDate>Fri, 18 Dec 2026 05:00:00 GMT</pubDate></item></channel></rss>""".encode()
    i = build.parse_feed(x, dict(name="Bing", url="https://www.bing.com/news/search?q=x&format=rss"), NOW)[0]
    assert i["link"] == "https://www.sabah.com.tr/spor/haber-1" and i["src"] == "Sabah" and i["img"] == "https://img/x.jpg"
    s = build.summarize(["Enes Sansar 18 Aralık 2026 Güncelleme : 18 Aralık 2026 Fotoğraf : Enes Sansar. Trabzonspor sahasında Galatasaray'ı 80-78 mağlup etti."], "Başlık", 2)
    assert "Fotoğraf" not in s and "mağlup" in s


def test_summary():
    t1 = "Merkez Bankası politika faizini yüzde 38'de sabit tuttu. Karar piyasalarda olumlu karşılandı. Dolar kuru günü düşüşle tamamladı."
    t2 = "Merkez Bankası politika faizini sabit tuttu. Ekonomistler kararın beklentiye uygun olduğunu söyledi."
    s = build.summarize([t1, t2], "Faiz kararı açıklandı", 2)
    assert 0 < len(s) <= 321 and build.summarize([], "x") == ""


def test_junk_and_retry():
    t = "EDITION CANLI Fenerbahçe Teknik Direktörü açıklamalarda bulundu BERLİN Moody's, Volkswagen'in kredi notu görünümünü negatife çevirdi. Karar şirketin zayıf nakit akışı nedeniyle alındı."
    assert build.deticker(t).startswith("BERLİN Moody")
    s = build.summarize(["İŞTE O POZİSYON: gol iptal edildi. https://t.co/x — TRT Spor (@trtspor) December 17. Trabzonspor maçı 80-78 kazandı ve ligde 5 maç sonra galip geldi."], "Başlık", 2)
    assert "t.co" not in s and "kazandı" in s
    seq = iter([("retry", "HTTP 503"), ("retry", "TimeoutError"), ("ok", {"a": 1})])
    old_once, old_sleep = build._once, build.time.sleep
    build._once, build.time.sleep = lambda *a: next(seq), lambda *_: None
    try:
        assert build._try_models(["m1"], "p", {}, "k", set()) == {"a": 1}
    finally:
        build._once, build.time.sleep = old_once, old_sleep


def test_ntfy():
    tp = [dict(name="Ekonomi", stories=[dict(title="Faiz sabit")]), dict(name="Bilim", stories=[])]
    p = build.ntfy_payload("k", "2026-12-19", tp, "https://x.github.io/Daily/")
    assert p["topic"] == "k" and p["message"] == "Ekonomi: Faiz sabit" and "1 haber" in p["title"] and p["click"].endswith("/Daily/")
    build.notify("d", tp)  # NTFY_TOPIC yok: sessizce çık


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
