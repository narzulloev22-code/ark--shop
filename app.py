from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

app = Flask(__name__)
app.secret_key = 'ark-shop-secret-key-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///arkshop.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ========================
#        МОДЕЛИ БД
# ========================

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    game_nick = db.Column(db.String(80), nullable=False)
    diamonds = db.Column(db.Integer, default=0)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Integer, nullable=False)
    category = db.Column(db.String(50), default='Разное')
    image_url = db.Column(db.String(200), default='')
    in_stock = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=True)
    type = db.Column(db.String(20))  # 'buy_diamonds', 'buy_item'
    amount = db.Column(db.Integer)
    description = db.Column(db.String(200))
    status = db.Column(db.String(20), default='completed')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='transactions')
    item = db.relationship('Item', backref='transactions')

class DiamondPackage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    diamonds = db.Column(db.Integer, nullable=False)
    price_rub = db.Column(db.Integer, nullable=False)
    bonus = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)

# ========================
#       УТИЛИТЫ
# ========================

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        user = User.query.get(session['user_id'])
        if not user or not user.is_admin:
            flash('Нет доступа!', 'error')
            return redirect(url_for('shop'))
        return f(*args, **kwargs)
    return decorated

def get_current_user():
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None

# ========================
#       ГЛАВНАЯ / АВТОРИЗАЦИЯ
# ========================

@app.route('/')
def index():
    user = get_current_user()
    items = Item.query.filter_by(in_stock=True).limit(6).all()
    packages = DiamondPackage.query.filter_by(is_active=True).all()
    return render_template('index.html', user=user, items=items, packages=packages)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        game_nick = request.form['game_nick'].strip()
        if User.query.filter_by(username=username).first():
            flash('Логин уже занят!', 'error')
            return render_template('register.html')
        user = User(
            username=username,
            password=generate_password_hash(password),
            game_nick=game_nick
        )
        db.session.add(user)
        db.session.commit()
        session['user_id'] = user.id
        flash('Аккаунт создан! Добро пожаловать!', 'success')
        return redirect(url_for('shop'))
    return render_template('register.html', user=None)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            flash('Добро пожаловать!', 'success')
            return redirect(url_for('shop'))
        flash('Неверный логин или пароль', 'error')
    return render_template('login.html', user=None)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# ========================
#         МАГАЗИН
# ========================

@app.route('/shop')
def shop():
    user = get_current_user()
    category = request.args.get('category', 'all')
    if category == 'all':
        items = Item.query.filter_by(in_stock=True).all()
    else:
        items = Item.query.filter_by(in_stock=True, category=category).all()
    categories = db.session.query(Item.category).distinct().all()
    categories = [c[0] for c in categories]
    return render_template('shop.html', user=user, items=items, categories=categories, current_category=category)

@app.route('/buy/<int:item_id>', methods=['POST'])
@login_required
def buy_item(item_id):
    user = get_current_user()
    item = Item.query.get_or_404(item_id)
    if not item.in_stock:
        flash('Товар недоступен', 'error')
        return redirect(url_for('shop'))
    if user.diamonds < item.price:
        flash(f'Недостаточно алмазов! Нужно: {item.price} 💎, у вас: {user.diamonds} 💎', 'error')
        return redirect(url_for('shop'))
    user.diamonds -= item.price
    transaction = Transaction(
        user_id=user.id,
        item_id=item.id,
        type='buy_item',
        amount=item.price,
        description=f'Покупка: {item.name}'
    )
    db.session.add(transaction)
    db.session.commit()
    flash(f'✅ Вы купили "{item.name}"! Товар будет выдан в игре ником: {user.game_nick}', 'success')
    return redirect(url_for('shop'))

# ========================
#    АЛМАЗЫ (ВАЛЮТА)
# ========================

@app.route('/diamonds')
def diamonds():
    user = get_current_user()
    packages = DiamondPackage.query.filter_by(is_active=True).all()
    return render_template('diamonds.html', user=user, packages=packages)

@app.route('/buy_diamonds/<int:pkg_id>', methods=['POST'])
@login_required
def buy_diamonds(pkg_id):
    user = get_current_user()
    package = DiamondPackage.query.get_or_404(pkg_id)
    # В реальном проекте тут была бы интеграция с платёжной системой
    # Сейчас просто начисляем (демо-режим)
    total = package.diamonds + package.bonus
    user.diamonds += total
    transaction = Transaction(
        user_id=user.id,
        type='buy_diamonds',
        amount=total,
        description=f'Пополнение: {package.name} (+{total} 💎)'
    )
    db.session.add(transaction)
    db.session.commit()
    flash(f'✅ Начислено {total} 💎 алмазов!', 'success')
    return redirect(url_for('profile'))

# ========================
#        ПРОФИЛЬ
# ========================

@app.route('/profile')
@login_required
def profile():
    user = get_current_user()
    transactions = Transaction.query.filter_by(user_id=user.id).order_by(Transaction.created_at.desc()).limit(20).all()
    return render_template('profile.html', user=user, transactions=transactions)

# ========================
#     ПАНЕЛЬ АДМИНА
# ========================

@app.route('/admin')
@admin_required
def admin():
    user = get_current_user()
    users_count = User.query.count()
    items_count = Item.query.count()
    transactions_count = Transaction.query.count()
    recent_transactions = Transaction.query.order_by(Transaction.created_at.desc()).limit(10).all()
    return render_template('admin/dashboard.html', user=user,
        users_count=users_count, items_count=items_count,
        transactions_count=transactions_count, recent_transactions=recent_transactions)

@app.route('/admin/items')
@admin_required
def admin_items():
    user = get_current_user()
    items = Item.query.all()
    return render_template('admin/items.html', user=user, items=items)

@app.route('/admin/items/add', methods=['GET', 'POST'])
@admin_required
def admin_add_item():
    user = get_current_user()
    if request.method == 'POST':
        item = Item(
            name=request.form['name'],
            description=request.form['description'],
            price=int(request.form['price']),
            category=request.form['category'],
            image_url=request.form.get('image_url', ''),
            in_stock=True
        )
        db.session.add(item)
        db.session.commit()
        flash('Товар добавлен!', 'success')
        return redirect(url_for('admin_items'))
    return render_template('admin/add_item.html', user=user)

@app.route('/admin/items/toggle/<int:item_id>')
@admin_required
def admin_toggle_item(item_id):
    item = Item.query.get_or_404(item_id)
    item.in_stock = not item.in_stock
    db.session.commit()
    return redirect(url_for('admin_items'))

@app.route('/admin/items/delete/<int:item_id>')
@admin_required
def admin_delete_item(item_id):
    item = Item.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    flash('Товар удалён', 'success')
    return redirect(url_for('admin_items'))

@app.route('/admin/users')
@admin_required
def admin_users():
    user = get_current_user()
    users = User.query.all()
    return render_template('admin/users.html', user=user, users=users)

@app.route('/admin/give_diamonds/<int:user_id>', methods=['POST'])
@admin_required
def admin_give_diamonds(user_id):
    target = User.query.get_or_404(user_id)
    amount = int(request.form['amount'])
    target.diamonds += amount
    transaction = Transaction(
        user_id=target.id,
        type='buy_diamonds',
        amount=amount,
        description=f'Выдано администратором: +{amount} 💎'
    )
    db.session.add(transaction)
    db.session.commit()
    flash(f'Выдано {amount} алмазов игроку {target.game_nick}', 'success')
    return redirect(url_for('admin_users'))

@app.route('/admin/packages')
@admin_required
def admin_packages():
    user = get_current_user()
    packages = DiamondPackage.query.all()
    return render_template('admin/packages.html', user=user, packages=packages)

@app.route('/admin/packages/add', methods=['POST'])
@admin_required
def admin_add_package():
    pkg = DiamondPackage(
        name=request.form['name'],
        diamonds=int(request.form['diamonds']),
        price_rub=int(request.form['price_rub']),
        bonus=int(request.form.get('bonus', 0))
    )
    db.session.add(pkg)
    db.session.commit()
    flash('Пакет добавлен!', 'success')
    return redirect(url_for('admin_packages'))

# ========================
#     ИНИЦИАЛИЗАЦИЯ БД
# ========================

def init_db():
    with app.app_context():
        db.create_all()
        # Создаём админа если нет
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                password=generate_password_hash('admin123'),
                game_nick='AdminARK',
                diamonds=9999,
                is_admin=True
            )
            db.session.add(admin)
        # Добавляем стартовые пакеты алмазов
        if DiamondPackage.query.count() == 0:
            packages = [
                DiamondPackage(name='Стартер', diamonds=100, price_rub=99, bonus=0),
                DiamondPackage(name='Стандарт', diamonds=500, price_rub=399, bonus=50),
                DiamondPackage(name='Премиум', diamonds=1000, price_rub=699, bonus=200),
                DiamondPackage(name='VIP', diamonds=3000, price_rub=1799, bonus=1000),
            ]
            db.session.add_all(packages)
        # Добавляем тестовые товары
        if Item.query.count() == 0:
            items = [
                Item(name='Анкилозавр', description='Мощный динозавр для добычи ресурсов', price=150, category='Динозавры', image_url='https://cdn-icons-png.flaticon.com/512/616/616408.png'),
                Item(name='РПГ', description='Ракетный гранатомёт, убойная штука!', price=200, category='Оружие', image_url='https://cdn-icons-png.flaticon.com/512/2782/2782076.png'),
                Item(name='x50 патронов', description='50 патронов для снайперской винтовки', price=50, category='Патроны', image_url='https://cdn-icons-png.flaticon.com/512/854/854894.png'),
                Item(name='Бронежилет Tek', description='Лучшая броня в игре', price=500, category='Броня', image_url='https://cdn-icons-png.flaticon.com/512/2821/2821637.png'),
                Item(name='Гатлинг Tek', description='Автоматическая турель Tek', price=800, category='Оружие', image_url='https://cdn-icons-png.flaticon.com/512/2910/2910791.png'),
                Item(name='x1000 Металла', description='Слитки металла', price=80, category='Ресурсы', image_url='https://cdn-icons-png.flaticon.com/512/2820/2820447.png'),
            ]
            db.session.add_all(items)
        db.session.commit()
        print("✅ База данных готова!")
        print("👤 Логин: admin | Пароль: admin123")

@app.route('/admin/orders')
@admin_required
def admin_orders():
    user = get_current_user()
    type_filter = request.args.get('type', 'all')
    if type_filter == 'buy_item':
        orders = Transaction.query.filter_by(type='buy_item').order_by(Transaction.created_at.desc()).all()
    elif type_filter == 'buy_diamonds':
        orders = Transaction.query.filter_by(type='buy_diamonds').order_by(Transaction.created_at.desc()).all()
    else:
        orders = Transaction.query.order_by(Transaction.created_at.desc()).all()
    return render_template('admin/orders.html', user=user, orders=orders, type_filter=type_filter)
if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
