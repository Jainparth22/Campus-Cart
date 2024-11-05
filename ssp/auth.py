from flask import Blueprint, current_app, render_template, request, redirect, url_for, flash
from itsdangerous import BadData, URLSafeTimedSerializer
from .models import Users
from . import db, bcrypt
from .mail import send_reset_link
from flask_login import login_user, login_required, logout_user, current_user


auth = Blueprint('auth', __name__)

RESET_LINK_SECONDS = 30 * 60


@auth.route('/', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.role_id == 1:
            return redirect(url_for('student.home'))
        elif current_user.role_id == 2:
            return redirect(url_for('ssp.ssp_index'))
        elif current_user.role_id == 3:
            return redirect(url_for('admin.home'))

    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = Users.query.filter_by(email=email).first()

        if user and password and bcrypt.check_password_hash(user.password, password):
            login_user(user, remember=True)
            flash(f'Welcome back, {user.name}!', 'success')
            if user.role_id == 1:
                return redirect(url_for('student.home'))
            elif user.role_id == 2:
                return redirect(url_for('ssp.ssp_index'))
            elif user.role_id == 3:
                return redirect(url_for('admin.home'))
        else:
            flash('Invalid email or password.', 'danger')

    return render_template("login.html")


@auth.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        role = request.form.get('role')

        role_mapping = {'student': 1, 'service_professional': 2}
        role_id = role_mapping.get(role)

        if not all([name, email, password, confirm_password, role]):
            flash('All fields are required.', 'danger')
            return redirect(url_for('auth.register'))

        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return redirect(url_for('auth.register'))

        if role_id is None:
            flash('Invalid role selected.', 'danger')
            return redirect(url_for('auth.register'))

        if len(name) < 2:
            flash('Name must be at least 2 characters.', 'danger')
            return redirect(url_for('auth.register'))

        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return redirect(url_for('auth.register'))

        user = Users.query.filter_by(email=email).first()
        if user:
            flash('An account with that email already exists.', 'danger')
            return redirect(url_for('auth.register'))

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        is_verified = True if role_id == 1 else False  # Students auto-verified, SPs need admin approval

        new_user = Users(
            name=name,
            email=email,
            password=hashed_password,
            role_id=role_id,
            is_verified=is_verified
        )
        db.session.add(new_user)
        db.session.commit()

        if role_id == 2:
            flash('Account created! Please wait for admin verification before logging in.', 'success')
        else:
            flash('Account created successfully! Please log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template("register.html")


def _serializer():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='password-reset')


def reset_token(user):
    # Part of the current hash is signed in, so a link stops working once it has been used.
    return _serializer().dumps({'id': user.id, 'v': user.password[-12:]})


def _user_for_token(token):
    try:
        data = _serializer().loads(token, max_age=RESET_LINK_SECONDS)
    except BadData:
        return None
    user = db.session.get(Users, data['id'])
    return user if user and user.password[-12:] == data['v'] else None


@auth.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Send a reset link to the account's email. The reply never says whether the account exists."""
    if current_user.is_authenticated:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        user = Users.query.filter_by(email=email).first()
        if user:
            link = url_for('auth.reset_password', token=reset_token(user), _external=True)
            send_reset_link(user.email, link)
        flash('If that email is registered, a reset link has been sent. '
              'If nothing arrives, ask the admin.', 'info')
        return redirect(url_for('auth.login'))

    return render_template('forgot_password.html')


@auth.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Set a new password using the signed link."""
    if current_user.is_authenticated:
        return redirect(url_for('auth.login'))

    user = _user_for_token(token)
    if not user:
        flash('That reset link is invalid or has expired.', 'danger')
        return redirect(url_for('auth.forgot_password'))

    if request.method == 'POST':
        new_password = request.form.get('new_password', '')
        if len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
        elif new_password != request.form.get('confirm_password', ''):
            flash('Passwords do not match.', 'danger')
        else:
            user.password = bcrypt.generate_password_hash(new_password).decode('utf-8')
            db.session.commit()
            flash('Password reset successfully! Please log in with your new password.', 'success')
            return redirect(url_for('auth.login'))

    return render_template('resetpass.html', email=user.email, token=token)


@auth.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))
