"""İster 3.1: çekirdek servisin iç API'si. Ajan servisi bu uç noktaları araç olarak çağırır.

Her istek `X-Servis-Anahtari` başlığında paylaşılan anahtarı taşımalıdır; yoksa ya da
yanlışsa 401 (bkz. app/servis_anahtari.py). Tarayıcı arayüzünün kullandığı /api/* aynen kalır.

    GET  /ic/yerlesimler   yerleşim listesi (ajan sorudaki yer adını buradan çözer)
    GET  /ic/hava          hava kayıtları (?saat=&ilce=)
    POST /ic/risk          saatteki yol riskleri; isteğe bağlı `hava` ve `yollar`
    POST /ic/rota          en yakın hastaneye rota; isteğe bağlı `hava`

Sayıları (skor, durum, maliyet) yalnızca çekirdek hesaplar (İster 3.3). Gövdede `hava`
verilirse risk ve rota o kayıtlarla hesaplanır (İster 3.5: hava kaynağına ulaşılamayınca
ajanın elindeki son bilinen hava). Verilmezse data/hava.json kullanılır.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.hava import GecersizSaat, hava_listesi, saat_coz
from app.risk import EksikHava, tum_yollarin_riski
from app.rota import yol_karti
from app import depo
from app.rota import rota
from app.servis_anahtari import servis_anahtari_dogrula


def _hata(aciklama: str) -> dict:
    return {"description": aciklama,
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Hata"}}}}


class HavaKaydi(BaseModel):
    ilce: str = Field(min_length=1, examples=["Mutki"])
    kar_cm: float
    ruzgar_kmh: float
    sicaklik_c: float
    zaman: str | None = Field(default=None, description="Kaydın ait olduğu zaman (bilgi amaçlı)")


class RiskIstegi(BaseModel):
    saat: str | int = Field(examples=["10"])
    hava: list[HavaKaydi] | None = Field(default=None, description="Verilmezse data/hava.json")
    yollar: list[str] | None = Field(default=None, description="Yalnızca bu yol id'leri; verilmezse hepsi")


class RotaIstegi(BaseModel):
    kaynak: str = Field(min_length=1, examples=["K06"])
    arac: Literal["standart", "4x4"] = "standart"
    saat: str | int = Field(examples=["10"])
    hava: list[HavaKaydi] | None = Field(default=None, description="Verilmezse data/hava.json")


def _hava_sozlugu(kayitlar: list[HavaKaydi] | None) -> dict[str, dict] | None:
    """[HavaKaydi] -> {ilçe: kayıt}. Aynı ilçe iki kez verilirse 400 (hangisi geçerli belli değil)."""
    if kayitlar is None:
        return None
    sozluk: dict[str, dict] = {}
    for k in kayitlar:
        if k.ilce in sozluk:
            raise HTTPException(400, f"Hava kaydı bir ilçe için birden çok kez verildi: {k.ilce}")
        sozluk[k.ilce] = k.model_dump()
    return sozluk


def router_kur(baglanti) -> APIRouter:
    """Çekirdeğin veritabanıyla iç API router'ı.

    `baglanti`: bağlantıyı döndüren fonksiyon (her istekte çağrılır) ya da bağlantının kendisi.
    Fonksiyon verilince /ic ve /api her zaman aynı veritabanını kullanır; bağlantı sonradan
    değişse de (testler, yeniden yapılandırma) router eski bağlantıda kalmaz.
    """
    def conn_al():
        return baglanti() if callable(baglanti) else baglanti
    router = APIRouter(
        prefix="/ic",
        tags=["İç servis API (ajan için, paylaşılan anahtar)"],
        dependencies=[Depends(servis_anahtari_dogrula)],
        responses={401: _hata("Servis anahtarı eksik ya da yanlış"),
                   503: _hata("Çekirdekte servis anahtarı tanımlı değil")},
    )

    @router.get("/yerlesimler")
    def ic_yerlesimler():
        """Tüm yerleşimler (id, ad, ilçe, tür, hastane, nüfus, rakım, konum)."""
        return depo.yerlesimler(conn_al())

    @router.get("/hava")
    def ic_hava(saat: str | None = None, ilce: str | None = None):
        """Hava kayıtları; /api/hava ile aynı filtreler."""
        try:
            return hava_listesi(ilce, saat)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @router.post("/risk")
    def ic_risk(istek: RiskIstegi):
        """Saatteki yol riskleri (skor, etken dökümü, durum)."""
        try:
            sonuc = tum_yollarin_riski(conn_al(), istek.saat, _hava_sozlugu(istek.hava))
        except (GecersizSaat, EksikHava) as e:
            raise HTTPException(400, str(e))
        if istek.yollar is not None:
            bilinen = {r["id"] for r in sonuc}
            bilinmeyen = [y for y in istek.yollar if y not in bilinen]
            if bilinmeyen:
                raise HTTPException(404, f"Yol bulunamadı: {', '.join(bilinmeyen)}")
            istenen = set(istek.yollar)
            sonuc = [r for r in sonuc if r["id"] in istenen]
        return [yol_karti(r) for r in sonuc]

    @router.post("/rota", responses={404: _hata("Kaynak yerleşim bulunamadı")})
    def ic_rota(istek: RotaIstegi):
        """/api/rota ile aynı kurallar ve aynı cevap; gövdede `hava` verilirse o hava ile hesaplanır."""
        hava = _hava_sozlugu(istek.hava)
        try:
            saat_coz(istek.saat)
            conn = conn_al()
            if depo.yerlesim(conn, istek.kaynak) is None:
                raise HTTPException(404, f"Yerleşim bulunamadı: {istek.kaynak}")
            # /api/rota ile aynı fonksiyon (app/rota.py, İster 2.3): aynı kurallar, aynı cevap.
            sonuc = rota(conn, istek.kaynak, istek.arac, istek.saat, hava)
        except (GecersizSaat, EksikHava) as e:
            raise HTTPException(400, str(e))
        return {**sonuc, "hava_kaynagi": "istek" if istek.hava is not None else "cekirdek"}

    return router
