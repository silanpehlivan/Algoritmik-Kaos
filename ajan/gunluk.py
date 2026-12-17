"""İster 3.4: ajanın her adımı loglanır.

Her istek bir `istek_id` alır. Her adım tek satır JSON olarak stdout'a yazılır
(docker compose logs ajan) ve son isteklerin adımları bellekte tutulur
(GET /api/gunluk/{istek_id}).

    {"zaman": "...", "servis": "ajan", "istek_id": "3f2a9c1b", "adim": "arac_cagrisi",
     "sure_ms": 12.4, "arac": "rota", "durum_kodu": 200, "cagri_ms": 8.1}
"""
import json
import logging
import sys
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timezone

_log = logging.getLogger("ajan")
if not _log.handlers:
    _cikis = logging.StreamHandler(sys.stdout)
    _cikis.setFormatter(logging.Formatter("%(message)s"))
    _log.addHandler(_cikis)
    _log.setLevel(logging.INFO)
    _log.propagate = False

SAKLANAN_ISTEK = 200
_son_istekler: "OrderedDict[str, list[dict]]" = OrderedDict()
_kilit = threading.Lock()


class AdimGunlugu:
    """Bir isteğin adımları. `adim(ad, **ayrinti)` her çağrıda bir log satırı yazar."""

    def __init__(self, istek_id: str | None = None):
        self.istek_id = istek_id or uuid.uuid4().hex[:8]
        self._baslangic = time.perf_counter()
        self.adimlar: list[dict] = []
        with _kilit:
            _son_istekler[self.istek_id] = self.adimlar
            while len(_son_istekler) > SAKLANAN_ISTEK:
                _son_istekler.popitem(last=False)

    def adim(self, ad: str, **ayrinti) -> dict:
        kayit = {
            "zaman": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "servis": "ajan",
            "istek_id": self.istek_id,
            "adim": ad,
            "sure_ms": round((time.perf_counter() - self._baslangic) * 1000, 1),
            **ayrinti,
        }
        self.adimlar.append(kayit)
        _log.info(json.dumps(kayit, ensure_ascii=False, default=str))
        return kayit


def istek_adimlari(istek_id: str) -> list[dict] | None:
    with _kilit:
        adimlar = _son_istekler.get(istek_id)
        return list(adimlar) if adimlar is not None else None


def son_istekler(adet: int = 20) -> list[dict]:
    with _kilit:
        kayitlar = list(_son_istekler.items())[-adet:]
    return [{"istek_id": i, "adim_sayisi": len(a), "ilk_adim": a[0] if a else None} for i, a in reversed(kayitlar)]
