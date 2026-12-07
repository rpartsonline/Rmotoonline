"""
Klici – pregled dohodnih telefonskih klicev (iz digitalnega asistenta).

Dostop: samo zaposleni in admin. Kupci in računovodja so že omejeni
v app.py (before_request), tu je dodatna varovalka.
"""

from datetime import datetime

from flask import Blueprint, render_template, redirect, url_for, flash, abort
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
