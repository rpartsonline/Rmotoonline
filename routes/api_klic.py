"""
API vhod za zunanji telefonski asistent.

Sprejme povzetek telefonskega klica in ga zapiše kot KLIC (stran "Klici",
vidna samo zaposlenim).

VARNOST:
  - Zahteva API ključ iz okoljske spremenljivke CALL_API_KEY.
  - Ključ se pošlje v glavi  X-API-Key  ali v JSON polju  api_key.
  - Če CALL_API_KEY ni nastavljen, je endpoint onemogočen (503).

PRIMER (POST /api/klic):
  Glava:  X-API-Key: <tvoj_kljuc>
  Telo (JSON):
    {
      "stranka": "Janez Novak",
      "telefon": "040 123 456",
      "vozilo":  "VW Golf 1.9 TDI 2008",
      "zelja":   "Potrebuje zavorne ploščice spredaj, nujno do petka",
      "prepis":  "..."             # neobvezno - celoten prepis klica
    }

  Odgovor:  { "ok": true, "klic_id": 123 }
"""

import os
import hmac

from flask import Blueprint, request, jsonify
from models import db, Call

api_klic_bp = Blueprint("api_klic", __name__, url_prefix="/api")

MAX_LEN = 4000


def _preveri_kljuc():
    """Vrne (True, None) če je ključ pravilen, sicer (False, razlog)."""
    expected = os.environ.get("CALL_API_KEY", "").strip()
    if not expected:
        return False, "disabled"
    got = (request.headers.get("X-API-Key")
           or (request.get_json(silent=True) or {}).get("api_key")
           or "").strip()
    if not got or not hmac.compare_digest(got, expected):
        return False, "unauthorized"
    return True, None


def _ocisti(v, limit=500):
    if v is None:
        return ""
    return str(v).strip()[:limit]


@api_klic_bp.route("/klic", methods=["POST"])
def sprejmi_klic():
    ok, razlog = _preveri_kljuc()
    if not ok:
        if razlog == "disabled":
            return jsonify({"ok": False,
                            "napaka": "API ni nastavljen (manjka CALL_API_KEY)."}), 503
        return jsonify({"ok": False, "napaka": "Neveljaven API ključ."}), 401

    data = request.get_json(silent=True) or {}

    stranka = _ocisti(data.get("stranka"), 200)
    telefon = _ocisti(data.get("telefon"), 60)
    vozilo  = _ocisti(data.get("vozilo"), 300)
    zelja   = _ocisti(data.get("zelja") or data.get("povzetek"), MAX_LEN)
    prepis  = _ocisti(data.get("prepis"), MAX_LEN)

    if not (zelja or prepis or stranka):
        return jsonify({"ok": False, "napaka": "Prazen klic (ni podatkov)."}), 400

    try:
        klic = Call(
            customer_name=stranka,
            phone=telefon,
            vehicle=vozilo,
            zahteva=zelja,
            transcript=prepis,
            status="nov",
        )
        db.session.add(klic)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return jsonify({"ok": False, "napaka": f"Napaka pri shranjevanju: {e}"}), 500

    return jsonify({"ok": True, "klic_id": klic.id})


@api_klic_bp.route("/klic/test", methods=["GET"])
def test_kljuc():
    """Hitro preverjanje: ali API deluje in je ključ pravilen."""
    ok, razlog = _preveri_kljuc()
    if not ok:
        koda = 503 if razlog == "disabled" else 401
        return jsonify({"ok": False, "razlog": razlog}), koda
    return jsonify({"ok": True, "sporocilo": "API deluje, ključ je pravilen."})
