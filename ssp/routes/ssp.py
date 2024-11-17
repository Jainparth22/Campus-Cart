from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from ..models import Orders, ProblemReport, Notifications, Catalog
from .. import db
from ..orders import move, notify, release
from datetime import datetime
from sqlalchemy import func

ssp = Blueprint('ssp', __name__)

CATEGORIES = {'grocery', 'stationery', 'printing'}


def ssp_required(f):
    """Decorator to require service provider role"""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role_id != 2:
            flash('Service Provider access required.', 'danger')
            return redirect(url_for('auth.login'))
        if not current_user.is_verified:
            flash('Your account is pending admin verification.', 'warning')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function


def _my_orders(statuses):
    """Orders assigned to this vendor at checkout."""
    return Orders.query.filter(
        Orders.ssp_id == current_user.id, Orders.status.in_(statuses)
    ).order_by(Orders.order_date.desc()).all()


@ssp.route('/dashboard')
@login_required
@ssp_required
def ssp_index():
    mine = Orders.query.filter(Orders.ssp_id == current_user.id)
    total_revenue = db.session.query(func.sum(Orders.total_price)).filter(
        Orders.ssp_id == current_user.id,
        Orders.status == 'Completed'
    ).scalar() or 0

    stats = {
        'pending': mine.filter(Orders.status == 'Pending').count(),
        'active': mine.filter(Orders.status.in_(['Accepted', 'In Progress'])).count(),
        'completed': mine.filter(Orders.status == 'Completed').count(),
        'catalog': Catalog.query.filter_by(service_professional_id=current_user.id, status='active').count(),
        'total_revenue': round(total_revenue, 2),
    }
    return render_template('service_professional/home.html', stats=stats)


@ssp.route('/order_requests')
@login_required
@ssp_required
def order_requests():
    return render_template('service_professional/order-request.html', orders=_my_orders(['Pending']))


@ssp.route('/update_order_status/<int:order_id>', methods=['POST'])
@login_required
@ssp_required
def update_order_status(order_id):
    status = request.form.get('status')
    eta = (request.form.get('eta') or '')[:50]
    if status not in ('Accepted', 'Rejected'):
        flash('Invalid status.', 'danger')
        return redirect(url_for('ssp.order_requests'))

    if not move(order_id, ['Pending'], status, Orders.ssp_id, current_user.id,
                eta=eta if status == 'Accepted' else None):
        db.session.rollback()
        flash('That order is not waiting for your reply.', 'danger')
        return redirect(url_for('ssp.order_requests'))

    if status == 'Rejected':
        order = release(order_id)
        refund = ' Your wallet has been refunded.' if order.payment_mode == 'Wallet' else ''
        message = f"Sorry, your order #{order.id} was rejected.{refund}"
    else:
        order = db.session.get(Orders, order_id, populate_existing=True)
        message = f"Your order #{order.id} has been accepted! ETA: {eta}."
    notify(order.user_id, message, status, order.eta)
    db.session.commit()

    flash(f"Order #{order_id} has been {status.lower()}.", 'success')
    return redirect(url_for('ssp.order_requests'))


@ssp.route('/active_orders')
@login_required
@ssp_required
def active_orders():
    return render_template('service_professional/active-orders.html',
                           orders=_my_orders(['Pending', 'Accepted', 'In Progress']))


@ssp.route('/complete_order/<int:order_id>', methods=['POST'])
@login_required
@ssp_required
def complete_order(order_id):
    if not move(order_id, ['Accepted', 'In Progress'], 'Completed', Orders.ssp_id, current_user.id):
        db.session.rollback()
        return jsonify({'success': False, 'message': 'Only your accepted orders can be completed'}), 409

    order = db.session.get(Orders, order_id, populate_existing=True)
    notify(order.user_id, f"Your order #{order.id} has been completed! Thank you for using CampusCart.", 'Completed')
    db.session.commit()
    return jsonify({'success': True, 'message': 'Order marked as completed'})


@ssp.route('/profile', methods=['GET', 'POST'])
@login_required
@ssp_required
def profile():
    if request.method == 'POST':
        current_user.gender = request.form.get('gender')
        current_user.service_type = request.form.get('service_type')
        current_user.phone = request.form.get('phone')
        current_user.address = request.form.get('address')
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('ssp.profile'))

    return render_template('service_professional/profile.html', user=current_user)


@ssp.route('/edit_catalog', methods=['GET', 'POST'])
@login_required
@ssp_required
def edit_catalog():
    # Only show THIS vendor's catalog items
    catalog_items = Catalog.query.filter_by(
        service_professional_id=current_user.id,
        status='active'
    ).all()

    if request.method == 'POST':
        try:
            item_names = request.form.getlist('item_name[]')
            prices = request.form.getlist('item_price[]')
            stocks = request.form.getlist('stock[]')
            categories = request.form.getlist('category[]')
            descriptions = request.form.getlist('description[]')
            image_urls = request.form.getlist('image_url[]')

            for i in range(len(item_names)):
                name = item_names[i].strip()
                if not name:
                    continue
                price, stock = float(prices[i]), int(stocks[i])
                if not 0 < price <= 100000 or not 0 <= stock <= 100000 or categories[i] not in CATEGORIES:
                    raise ValueError(f'Check the price, stock and category of {name}.')
                image = image_urls[i].strip() if i < len(image_urls) else ''
                db.session.add(Catalog(
                    service_professional_id=current_user.id,
                    item_name=name[:100],
                    price=price,
                    stock=stock,
                    category=categories[i],
                    description=(descriptions[i] if i < len(descriptions) else '')[:255],
                    image_url=image if image.startswith(('https://', 'http://')) else ''
                ))

            db.session.commit()
            flash('Catalog updated successfully!', 'success')
        except (ValueError, IndexError) as e:
            db.session.rollback()
            flash(f'Error updating catalog: {e}', 'danger')
        return redirect(url_for('ssp.edit_catalog'))

    return render_template('service_professional/edit-catalog.html', catalog_items=catalog_items)


@ssp.route('/delete_catalog_item/<int:catalog_id>', methods=['POST'])
@login_required
@ssp_required
def delete_catalog_item(catalog_id):
    item = Catalog.query.get_or_404(catalog_id)
    # Only allow vendor to delete their own items
    if item.service_professional_id != current_user.id:
        return jsonify({'success': False, 'message': 'Permission denied'}), 403
    item.status = 'deleted'
    db.session.commit()
    return jsonify({'success': True, 'message': 'Item deleted successfully'})


@ssp.route('/report', methods=['GET', 'POST'])
@login_required
@ssp_required
def report():
    if request.method == 'POST':
        description = request.form.get('description')
        if description:
            report = ProblemReport(description=description, user_id=current_user.id)
            db.session.add(report)
            db.session.commit()
            flash('Your problem has been reported successfully.', 'success')
        return redirect(url_for('ssp.report'))

    reports = ProblemReport.query.filter_by(user_id=current_user.id).order_by(ProblemReport.date_reported.desc()).all()
    return render_template('service_professional/report.html', reports=reports)


@ssp.route('/notifications')
@login_required
@ssp_required
def notifications():
    notifs = Notifications.query.filter_by(user_id=current_user.id).order_by(Notifications.created_date.desc()).all()
    return render_template('service_professional/notifications.html', notifications=notifs)


@ssp.route('/feedback')
@login_required
@ssp_required
def feedback():
    # Per-vendor stats
    total_orders = Orders.query.filter_by(ssp_id=current_user.id, status='Completed').count()
    total_revenue = db.session.query(func.sum(Orders.total_price)).filter(
        Orders.ssp_id == current_user.id, Orders.status == 'Completed'
    ).scalar() or 0
    pending_orders = Orders.query.filter_by(ssp_id=current_user.id, status='Pending').count()
    cancelled_orders = Orders.query.filter_by(ssp_id=current_user.id, status='Cancelled').count()

    # Ratings for this vendor's completed orders
    rated_orders = Orders.query.filter(
        Orders.ssp_id == current_user.id,
        Orders.rating.isnot(None)
    ).all()
    avg_rating = round(
        sum(o.rating for o in rated_orders) / len(rated_orders), 1
    ) if rated_orders else None

    stats = {
        'total_orders': total_orders,
        'total_revenue': round(total_revenue, 2),
        'pending_orders': pending_orders,
        'cancelled_orders': cancelled_orders,
        'avg_rating': avg_rating,
        'total_rated': len(rated_orders),
    }
    return render_template('service_professional/feedback.html', stats=stats)