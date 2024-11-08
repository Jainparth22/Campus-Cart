"""Order rules shared by students and service providers."""
from datetime import datetime

from . import db
from .models import Catalog, Notifications, Orders, Users


def notify(user_id, message, status=None, eta=None):
    db.session.add(Notifications(
        user_id=user_id, message=message[:255], status=status, eta=eta,
        event_type="order_update", created_date=datetime.utcnow(),
    ))


def move(order_id, allowed_from, new_status, owner_column, owner_id, **changes):
    """Change an order's status only if it is in an allowed state and belongs to the caller.

    The check and the write are one UPDATE, so two requests cannot both succeed.
    """
    return Orders.query.filter(
        Orders.id == order_id,
        Orders.status.in_(allowed_from),
        owner_column == owner_id,
    ).update({"status": new_status, **changes}, synchronize_session=False) == 1


def release(order_id):
    """Undo a cancelled or rejected order: return stock and refund the wallet."""
    order = db.session.get(Orders, order_id, populate_existing=True)
    for item in order.items:
        Catalog.query.filter_by(id=item.catalog_id).update(
            {"stock": Catalog.stock + item.quantity}, synchronize_session=False)
    if order.payment_mode == "Wallet":
        Users.query.filter_by(id=order.user_id).update(
            {"wallet_balance": Users.wallet_balance + order.total_price}, synchronize_session=False)
    return order
