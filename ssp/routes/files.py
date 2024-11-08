from flask import Blueprint, abort, current_app, send_from_directory
from flask_login import current_user, login_required

from .. import db
from ..models import Orders

files = Blueprint("files", __name__)


@files.route("/order/<int:order_id>")
@login_required
def order_file(order_id):
    """The print file of an order, for its student, its vendor or the admin."""
    order = db.session.get(Orders, order_id)
    allowed = order and (current_user.role_id == 3 or current_user.id in (order.user_id, order.ssp_id))
    if not allowed or not order.file_path:
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], order.file_path, as_attachment=True)
