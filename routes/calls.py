"""
Klici – pregled dohodnih telefonskih klicev (iz digitalnega asistenta).

Dostop: samo zaposleni in admin. Kupci in računovodja so že omejeni
v app.py (before_request), tu je dodatna varovalka.
"""

from datetime import datetime

from flask import Blueprint, render_template, redirect, url_for, flash, abort, request
from flask_login import login_required, current_user

from models import db, Call

calls_bp = Blueprint("calls", __name__, url_prefix="/klici")


def _samo_osebje():
    role = getattr(current_user, "role", "")
    if role in ("kupec", "racunovodja"):
        abort(403)


@calls_bp.route("/")
@login_required
def list_calls():
    _samo_osebje()
    calls = Call.query.order_by(Call.status.asc(), Call.created_at.desc()).all()
    nov_count = Call.query.filter_by(status="nov").count()
    return render_template("calls/list.html", calls=calls, nov_count=nov_count)


@calls_bp.route("/nov", methods=["GET", "POST"])
@login_required
def new_call():
    """Ročni vnos klica (zaposleni vpiše klic, ko stranka pokliče)."""
    _samo_osebje()
    if request.method == "POST":
        stranka = (request.form.get("stranka") or "").strip()[:200]
        telefon = (request.form.get("telefon") or "").strip()[:60]
        vozilo  = (request.form.get("vozilo") or "").strip()[:300]
        zelja   = (request.form.get("zelja") or "").strip()[:4000]

        if not (stranka or telefon or zelja):
            flash("Vnesi vsaj stranko, telefon ali željo.", "warning")
            return render_template("calls/nov.html", form=request.form)

        c = Call(
            customer_name=stranka,
            phone=telefon,
            vehicle=vozilo,
            zahteva=zelja,
            status="nov",
        )
        db.session.add(c)
        db.session.commit()
        flash("Klic zabeležen.", "success")
        return redirect(url_for("calls.list_calls"))

    return render_template("calls/nov.html", form={})


@calls_bp.route("/<int:call_id>/tiskaj")
@login_required
def print_call(call_id):
    """Natisljiv izpis klica (odpre se in samodejno sproži tiskanje)."""
    _samo_osebje()
    c = Call.query.get_or_404(call_id)
    return render_template("calls/print.html", c=c)


@calls_bp.route("/<int:call_id>/obdelan", methods=["POST"])
@login_required
def mark_handled(call_id):
    _samo_osebje()
    c = Call.query.get_or_404(call_id)
    if c.status != "obdelan":
        c.status = "obdelan"
        c.handled_by_id = current_user.id
        c.handled_at = datetime.utcnow()
    else:
        c.status = "nov"
        c.handled_by_id = None
        c.handled_at = None
    db.session.commit()
    return redirect(url_for("calls.list_calls"))


@calls_bp.route("/<int:call_id>/izbrisi", methods=["POST"])
@login_required
def delete_call(call_id):
    _samo_osebje()
    c = Call.query.get_or_404(call_id)
    db.session.delete(c)
    db.session.commit()
    flash("Klic izbrisan.", "success")
    return redirect(url_for("calls.list_calls"))
