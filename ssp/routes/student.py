import os
import secrets

from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify, current_app
from flask_login import login_required, current_user, logout_user
from ..models import Users, Carts, Orders, ProblemReport, OrderItems, Notifications, Catalog
from .. import db
from ..orders import move, notify, release
from datetime import datetime

student = Blueprint('student', __name__)

DELIVERY_FEE = 30
MAX_QUANTITY = 100
ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.txt', '.png', '.jpg', '.jpeg'}


def student_required(f):
    """Decorator to require student role"""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role_id != 1:
            flash('Student access required.', 'danger')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function


@student.route('/home')
@login_required
@student_required
def home():
    unread_count = Notifications.query.filter_by(user_id=current_user.id, is_read=False).count()
    active_orders = Orders.query.filter(
        Orders.user_id == current_user.id,
        Orders.status.in_(['Pending', 'Accepted', 'In Progress'])
    ).count()
    cart_count = Carts.query.filter_by(user_id=current_user.id, status='In Cart').count()

    stats = {
        'unread_notifications': unread_count,
        'active_orders': active_orders,
        'cart_items': cart_count
    }
    return render_template('student/home.html', stats=stats)


@student.route('/profile', methods=['GET', 'POST'])
@login_required
@student_required
def profile():
    if request.method == 'POST':
        current_user.gender = request.form.get('gender')
        current_user.phone = request.form.get('phone')
        current_user.block_no = request.form.get('block_no')
        current_user.address = request.form.get('address')
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('student.profile'))

    incomplete = not all([current_user.gender, current_user.block_no])
    return render_template('student/profile.html', user=current_user, incomplete=incomplete)


@student.route('/grocery')
@login_required
@student_required
def grocery():
    query = request.args.get('q', '')
    sort = request.args.get('sort', '')
    
    q = Catalog.query.filter_by(category='grocery', status='active')
    if query:
        q = q.filter(Catalog.item_name.ilike(f'%{query}%'))
    
    if sort == 'price_asc':
        q = q.order_by(Catalog.price.asc())
    elif sort == 'price_desc':
        q = q.order_by(Catalog.price.desc())
        
    items = q.all()
    return render_template('student/grocery.html', items=items, query=query, sort=sort)


@student.route('/printing')
@login_required
@student_required
def printing():
    query = request.args.get('q', '')
    sort = request.args.get('sort', '')
    
    q = Catalog.query.filter_by(category='printing', status='active')
    if query:
        q = q.filter(Catalog.item_name.ilike(f'%{query}%'))
    
    if sort == 'price_asc':
        q = q.order_by(Catalog.price.asc())
    elif sort == 'price_desc':
        q = q.order_by(Catalog.price.desc())
        
    items = q.all()
    return render_template('student/printing.html', items=items, query=query, sort=sort)


@student.route('/stationary')
@login_required
@student_required
def stationary():
    query = request.args.get('q', '')
    sort = request.args.get('sort', '')
    
    q = Catalog.query.filter_by(category='stationery', status='active')
    if query:
        q = q.filter(Catalog.item_name.ilike(f'%{query}%'))
    
    if sort == 'price_asc':
        q = q.order_by(Catalog.price.asc())
    elif sort == 'price_desc':
        q = q.order_by(Catalog.price.desc())
        
    items = q.all()
    return render_template('student/stationary.html', items=items, query=query, sort=sort)


@student.route('/add_to_cart', methods=['POST'])
@login_required
@student_required
def add_to_cart():
    # Only the item id and quantity come from the browser. Name and price come from the catalog.
    item = db.session.get(Catalog, request.form.get('item_id', type=int) or 0)
    quantity = request.form.get('quantity', type=int)
    if not item or item.status != 'active' or not item.service_professional_id:
        return 'That item is not available', 404
    if not quantity or not 1 <= quantity <= MAX_QUANTITY:
        return 'Invalid quantity', 400
    if quantity > item.stock:
        return 'Not enough stock', 409

    cart_item = Carts(
        user_id=current_user.id,
        catalog_id=item.id,
        product_name=item.item_name,
        quantity=quantity,
        price=item.price,
        total_price=item.price * quantity,
        status='In Cart',
        notes=request.form.get('notes', '')[:500],
    )
    db.session.add(cart_item)
    db.session.commit()
    return 'Success'


@student.route('/cart')
@login_required
@student_required
def cart():
    cart_items = Carts.query.filter_by(user_id=current_user.id, status='In Cart').all()
    # Show today's prices, which are what checkout charges.
    for row in cart_items:
        item = db.session.get(Catalog, row.catalog_id)
        if item and item.price != row.price:
            row.price = item.price
            row.calculate_total_price()
    db.session.commit()
    total_amount = sum(item.total_price for item in cart_items)
    return render_template('student/cart.html', cart_items=cart_items, total_amount=total_amount)


@student.route('/update_cart/<int:cart_id>', methods=['POST'])
@login_required
@student_required
def update_cart(cart_id):
    item = Carts.query.get_or_404(cart_id)
    if item.user_id != current_user.id:
        flash('Permission denied.', 'danger')
        return redirect(url_for('student.cart'))

    new_quantity = request.form.get('quantity', type=int)
    if new_quantity is None or new_quantity > MAX_QUANTITY:
        flash('Invalid quantity.', 'danger')
        return redirect(url_for('student.cart'))
    if new_quantity <= 0:
        db.session.delete(item)
        flash('Item removed from cart.', 'success')
    else:
        item.quantity = new_quantity
        item.calculate_total_price()
        flash('Cart updated.', 'success')
    db.session.commit()
    return redirect(url_for('student.cart'))


@student.route('/remove_from_cart/<int:cart_id>', methods=['POST'])
@login_required
@student_required
def remove_from_cart(cart_id):
    item = Carts.query.get_or_404(cart_id)
    if item.user_id != current_user.id:
        flash('Permission denied.', 'danger')
        return redirect(url_for('student.cart'))

    db.session.delete(item)
    db.session.commit()
    flash('Item removed from cart.', 'success')
    return redirect(url_for('student.cart'))


class CheckoutError(Exception):
    pass


def _place_orders(payment_mode, uploaded_file):
    """One order per vendor, in a single transaction: all of it happens or none of it."""
    rows = Carts.query.filter_by(user_id=current_user.id, status='In Cart').all()
    if not rows:
        raise CheckoutError('Your cart is empty.')

    by_vendor, printing_vendors = {}, set()
    for row in rows:
        item = db.session.get(Catalog, row.catalog_id)
        if not item or item.status != 'active':
            raise CheckoutError(f'{row.product_name} is no longer available.')
        by_vendor.setdefault(item.service_professional_id, []).append((item, row.quantity))
        if item.category == 'printing':
            printing_vendors.add(item.service_professional_id)

    extension = ''
    if uploaded_file and uploaded_file.filename:
        extension = os.path.splitext(uploaded_file.filename)[1].lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise CheckoutError('Print files must be PDF, Word, text or image files.')
    elif printing_vendors:
        raise CheckoutError('A document file is required for printing orders. Please attach your file.')

    # Claim the cart first, so a double submit cannot order it twice.
    claimed = Carts.query.filter(Carts.id.in_([r.id for r in rows])).delete(synchronize_session=False)
    if claimed != len(rows):
        raise CheckoutError('Your cart changed. Please check it and try again.')

    placed = []
    for index, (vendor_id, lines) in enumerate(by_vendor.items()):
        for item, quantity in lines:
            taken = Catalog.query.filter(Catalog.id == item.id, Catalog.stock >= quantity).update(
                {'stock': Catalog.stock - quantity}, synchronize_session=False)
            if not taken:
                raise CheckoutError(f'Not enough stock of {item.item_name}.')

        total = sum(item.price * quantity for item, quantity in lines)
        if index == 0:
            total += DELIVERY_FEE  # one delivery fee per checkout
        total = round(total, 2)

        if payment_mode == 'Wallet':
            paid = Users.query.filter(Users.id == current_user.id, Users.wallet_balance >= total).update(
                {'wallet_balance': Users.wallet_balance - total}, synchronize_session=False)
            if not paid:
                raise CheckoutError('Insufficient wallet balance!')

        order = Orders(user_id=current_user.id, ssp_id=vendor_id, total_price=total, status='Pending',
                       payment_mode=payment_mode, order_date=datetime.utcnow())
        db.session.add(order)
        db.session.flush()
        for item, quantity in lines:
            db.session.add(OrderItems(order_id=order.id, catalog_id=item.id, product_name=item.item_name,
                                      quantity=quantity, price=item.price, total_price=item.price * quantity))
        notify(current_user.id, f'Order #{order.id} placed! Mode: {payment_mode}. Total: \u20b9{total}', 'Pending')
        placed.append(order)

    # The file goes only to the printing vendor's order.
    if extension and printing_vendors:
        for order in placed:
            if order.ssp_id in printing_vendors:
                order.file_path = secrets.token_hex(16) + extension
                uploaded_file.stream.seek(0)
                uploaded_file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], order.file_path))
    return placed


@student.route('/confirm_order', methods=['POST'])
@login_required
@student_required
def confirm_order():
    payment_mode = request.form.get('payment_mode', 'COD')
    if payment_mode not in ('COD', 'Wallet'):
        payment_mode = 'COD'
    try:
        placed = _place_orders(payment_mode, request.files.get('print_file'))
        db.session.commit()
    except CheckoutError as error:
        db.session.rollback()
        flash(str(error), 'danger')
        return redirect(url_for('student.cart'))

    flash('Order placed successfully!' if len(placed) == 1
          else f'Placed {len(placed)} orders, one for each service provider.', 'success')
    return redirect(url_for('student.orders'))


@student.route('/rate_order/<int:order_id>', methods=['POST'])
@login_required
@student_required
def rate_order(order_id):
    order = Orders.query.get_or_404(order_id)
    if order.user_id != current_user.id:
        return 'Unauthorized', 403

    rating = request.form.get('rating', type=int)
    if order.status != 'Completed':
        flash('You can only rate completed orders.', 'warning')
    elif order.rating:
        flash('You have already rated this order.', 'warning')
    elif not rating or not 1 <= rating <= 5:
        flash('Choose a rating from 1 to 5.', 'warning')
    else:
        order.rating = rating
        order.review = (request.form.get('review') or '')[:500]
        db.session.commit()
        flash('Thank you for your feedback!', 'success')

    return redirect(url_for('student.orders'))


@student.route('/orders')
@login_required
@student_required
def orders():
    active_orders = Orders.query.filter(
        Orders.user_id == current_user.id,
        Orders.status.in_(['Pending', 'Accepted', 'In Progress'])
    ).order_by(Orders.order_date.desc()).all()

    past_orders = Orders.query.filter(
        Orders.user_id == current_user.id,
        Orders.status.in_(['Completed', 'Cancelled', 'Rejected'])
    ).order_by(Orders.order_date.desc()).all()

    return render_template('student/orders.html', orders=active_orders, past_orders=past_orders)


@student.route('/cancel_order/<int:order_id>', methods=['POST'])
@login_required
@student_required
def cancel_order(order_id):
    if not move(order_id, ['Pending'], 'Cancelled', Orders.user_id, current_user.id):
        db.session.rollback()
        flash('Only your own pending orders can be cancelled.', 'danger')
        return redirect(url_for('student.orders'))

    order = release(order_id)
    refund = ' Your wallet has been refunded.' if order.payment_mode == 'Wallet' else ''
    notify(current_user.id, f'Order #{order.id} has been cancelled.{refund}', 'Cancelled')
    db.session.commit()

    flash('Order cancelled successfully.' + refund, 'success')
    return redirect(url_for('student.orders'))


@student.route('/notifications')
@login_required
@student_required
def notifications():
    notifs = Notifications.query.filter_by(user_id=current_user.id).order_by(Notifications.created_date.desc()).all()
    return render_template('student/notifications.html', notifications=notifs)


@student.route('/mark_notification_read/<int:notification_id>', methods=['POST'])
@login_required
@student_required
def mark_notification_read(notification_id):
    notification = Notifications.query.get(notification_id)
    if notification and notification.user_id == current_user.id:
        notification.is_read = True
        db.session.commit()
    return '', 204


@student.route('/report_prblm', methods=['GET', 'POST'])
@login_required
@student_required
def report_prblm():
    if request.method == 'POST':
        description = request.form.get('description')
        if description:
            report = ProblemReport(description=description, user_id=current_user.id)
            db.session.add(report)
            db.session.commit()
            flash('Your problem has been reported successfully.', 'success')
        return redirect(url_for('student.report_prblm'))

    reports = ProblemReport.query.filter_by(user_id=current_user.id).order_by(ProblemReport.date_reported.desc()).all()
    return render_template('report_prblm.html', reports=reports)


@student.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))