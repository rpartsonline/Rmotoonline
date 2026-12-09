"""
API vhod za Retell (telefonski AI asistent).

Retell po koncu klica pošlje webhook "call_analyzed". Iz njega vzamemo
podatke in jih zapišemo kot KLIC (stran "Klici", vidna samo zaposlenim).

VARNOST:
  - V URL dodaš ?token=<CALL_API_KEY>  (ista spremenljivka kot za /api/klic).
  - Če CALL_API_KEY ni nastavljen ali token ne ustreza -> 401.

OBLIKA RETELL WEBHOOKA (call_analyzed):
  {
    "event": "call_analyzed",
    "call": {
      "from_number": "+386...",
      "transcript": "cel prepis ...",
      "call_analysis": {
        "call_summary": "povzetek ...",
        "custom_analysis_data": {
          "customer_name": "...",
          "vehicle": "...",
          "request": "..."
        }
      }
    }
  }

Polja v custom_analysis_data so tista, ki jih definiraš v Retellu
(Post call extraction). Endpoint prebere customer_name / vehicle / request
(sprejme tudi slovenske nazive ime_stranke / vozilo / zelja).
"""

import os
import re
import hmac

from flask import Blueprint, request, jsonify
from models import db, Call

api_retell_bp = Blueprint("api_retell", __name__, url_prefix="/api")

MAX_LEN = 6000


def _ocisti(v, limit=500):
    if v is None:
        return ""
    return str(v).strip()[:limit]


def _token_ok():
    expected = os.environ.get("CALL_API_KEY", "").strip()
    if not expected:
        return False
    got = (request.args.get("token")
           or request.headers.get("X-API-Key")
           or "").strip()
    return bool(got) and hmac.compare_digest(got, expected)


@api_retell_bp.route("/retell", methods=["POST"])
def retell_webhook():
    if not _token_ok():
        return jsonify({"ok": False, "napaka": "Neveljaven ali manjkajoč token."}), 401

    data = request.get_json(silent=True) or {}
    event = (data.get("event") or data.get("event_type") or "").strip()

    # Zapišemo samo ob končni analizi klica. Ostale dogodke
    # (call_started, call_ended, transcript_updated ...) samo potrdimo.
    if event not in ("call_analyzed", "call_analysis"):
        return jsonify({"ok": True, "ignored": event}), 200

    call = data.get("call") or {}
    analysis = call.get("call_analysis") or data.get("call_analysis") or {}
    custom = analysis.get("custom_analysis_data") or {}

    telefon = _ocisti(call.get("from_number"), 60)
    stranka = _ocisti(custom.get("customer_name") or custom.get("ime_stranke"), 200)
    vozilo  = _ocisti(custom.get("vehicle") or custom.get("vozilo"), 300)
    zelja   = _ocisti(custom.get("request") or custom.get("zelja")
                      or analysis.get("call_summary"), MAX_LEN)
    prepis  = _ocisti(call.get("transcript"), MAX_LEN)

    # Če res ni nič uporabnega (nepovezan klic brez pogovora), ne zapisujemo.
    if not (stranka or telefon or zelja or prepis):
        return jsonify({"ok": True, "empty": True}), 200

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

    return jsonify({"ok": True, "klic_id": klic.id}), 200


@api_retell_bp.route("/retell/test", methods=["GET"])
def retell_test():
    """Hitro preverjanje: ali endpoint deluje in je token pravilen."""
    if not _token_ok():
        return jsonify({"ok": False, "razlog": "token"}), 401
    return jsonify({"ok": True, "sporocilo": "Retell endpoint deluje, token je pravilen."})


def _zadnjih8(num):
    """Zadnjih 8 številk telefonske številke (za primerjavo različnih zapisov)."""
    d = re.sub(r"\D", "", num or "")
    return d[-8:] if len(d) >= 8 else ""


@api_retell_bp.route("/retell/inbound", methods=["POST"])
def retell_inbound():
    """INBOUND webhook: Retell ob dohodnem klicu pošlje številko klicatelja;
    poiščemo stranko v bazi in vrnemo njeno ime kot dinamične spremenljivke.

    Spremenljivke MORAJO biti vgnezdene pod 'call_inbound'. Ob kakršnikoli
    težavi (ali če stranke ni) vrnemo prazne vrednosti, da se klic ne prekine.
    """
    prazno = {"call_inbound": {"dynamic_variables": {
        "ime_stranke": "", "stranka_znana": "ne", "pozdrav_ime": ""}}}

    # Ob napačnem tokenu ne blokiramo klica – samo ne iščemo stranke.
    if not _token_ok():
        return jsonify(prazno), 200

    try:
        data = request.get_json(silent=True) or {}
        ci = data.get("call_inbound") or {}
        from_number = ci.get("from_number") or data.get("from_number") or ""
        cilj = _zadnjih8(from_number)
        if not cilj:
            return jsonify(prazno), 200

        from models import Customer
        rows = (db.session.query(Customer.name, Customer.phone)
                .filter(Customer.phone.isnot(None)).all())
        for ime_polje, tel in rows:
            if _zadnjih8(tel) == cilj and (ime_polje or "").strip():
                polno = ime_polje.strip()
                prvo = polno.split()[0] if polno.split() else polno
                return jsonify({"call_inbound": {"dynamic_variables": {
                    "ime_stranke": polno,
                    "stranka_znana": "da",
                    "pozdrav_ime": ", " + prvo,
                }}}), 200
    except Exception:
        pass

    return jsonify(prazno), 200
