# -*- coding: utf-8 -*-
import sqlite3
import hashlib
import time
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, g, flash

app = Flask(__name__)
app.secret_key = 'supersecretkeychangeit'

# ==================== БАЗА ДАННЫХ ====================
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect('clicker.db')
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        # Таблица пользователей
        db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                money REAL DEFAULT 0,
                click_level INTEGER DEFAULT 0,
                autoclick_level INTEGER DEFAULT 0,
                total_clicks INTEGER DEFAULT 0,
                background_skin INTEGER DEFAULT 0,
                reached_quadrillion INTEGER DEFAULT 0,
                reach_date TEXT,
                hardware_id TEXT
            )
        ''')
        # Таблица банов
        db.execute('''
            CREATE TABLE IF NOT EXISTS bans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_type TEXT NOT NULL,  -- 'username', 'hardware', 'ip'
                target_value TEXT NOT NULL,
                reason TEXT,
                banned_by TEXT,
                banned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                active BOOLEAN DEFAULT 1
            )
        ''')
        # Таблица предупреждений
        db.execute('''
            CREATE TABLE IF NOT EXISTS warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                warning_text TEXT,
                warned_by TEXT,
                warned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        # Таблица транзакций
        db.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount REAL,
                type TEXT,  -- 'credit', 'debit', 'cheat'
                note TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        # Таблица сообщений
        db.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                message TEXT,
                sent_by TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                read BOOLEAN DEFAULT 0
            )
        ''')
        db.commit()

# ==================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ====================
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def get_user(user_id):
    db = get_db()
    return db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()

def get_user_by_username(username):
    db = get_db()
    return db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()

def update_user(user_id, money=None, click_level=None, autoclick_level=None,
                total_clicks=None, background_skin=None, reached_quadrillion=None,
                hardware_id=None):
    db = get_db()
    fields = []
    params = []
    if money is not None:
        fields.append('money = ?')
        params.append(money)
    if click_level is not None:
        fields.append('click_level = ?')
        params.append(click_level)
    if autoclick_level is not None:
        fields.append('autoclick_level = ?')
        params.append(autoclick_level)
    if total_clicks is not None:
        fields.append('total_clicks = ?')
        params.append(total_clicks)
    if background_skin is not None:
        fields.append('background_skin = ?')
        params.append(background_skin)
    if reached_quadrillion is not None:
        fields.append('reached_quadrillion = ?')
        params.append(reached_quadrillion)
    if hardware_id is not None:
        fields.append('hardware_id = ?')
        params.append(hardware_id)
    if not fields:
        return
    params.append(user_id)
    db.execute(f'UPDATE users SET {", ".join(fields)} WHERE id = ?', params)
    db.commit()

def get_click_power(level):
    return 2 ** level

def get_autoclick_income(level):
    return level

def get_click_upgrade_cost(level):
    return int(10 * (3 ** level))

def get_autoclick_upgrade_cost(level):
    return int(100 * ((level + 1) ** 2))

def get_hardware_id():
    user_agent = request.headers.get('User-Agent', 'unknown')
    accept_lang = request.headers.get('Accept-Language', 'unknown')
    ip = request.remote_addr
    if request.headers.get('X-Forwarded-For'):
        ip = request.headers.get('X-Forwarded-For').split(',')[0].strip()
    raw = f"{ip}_{user_agent}_{accept_lang}"
    return hashlib.sha256(raw.encode()).hexdigest()

def is_admin():
    if 'user_id' not in session:
        return False
    user = get_user(session['user_id'])
    return user and user['username'] == 'admin'

SKINS = [
    {'id': 0, 'name': 'Чёрный', 'price': 0, 'color': '#000000'},
    {'id': 1, 'name': 'Тёмно-синий', 'price': 1000, 'color': '#0a192f'},
    {'id': 2, 'name': 'Космос', 'price': 5000, 'color': '#1a1a2e'},
    {'id': 3, 'name': 'Зелёный', 'price': 10000, 'color': '#0f3d1e'},
    {'id': 4, 'name': 'Фиолетовый', 'price': 25000, 'color': '#2d1b3d'},
    {'id': 5, 'name': 'Золотой', 'price': 50000, 'color': '#3d2b1f'},
]

# ==================== ЛОГИРОВАНИЕ IP И ПРОВЕРКА БАНОВ ====================
@app.before_request
def before_request():
    # Логируем IP в консоль
    ip = request.remote_addr
    if request.headers.get('X-Forwarded-For'):
        ip = request.headers.get('X-Forwarded-For').split(',')[0].strip()
    request.real_ip = ip
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 👤 IP: {ip} → {request.path}")

    # Пропускаем статику и страницу входа
    if request.path.startswith('/static') or request.path == '/login' or request.path == '/favicon.ico':
        return

    # Проверка бана
    db = get_db()
    banned = False
    ban_reason = ''
    banned_by = ''
    banned_at = ''

    # Проверка по IP
    ban = db.execute('SELECT * FROM bans WHERE target_type = "ip" AND target_value = ? AND active = 1', (ip,)).fetchone()
    if ban:
        banned = True
        ban_reason = ban['reason']
        banned_by = ban['banned_by']
        banned_at = ban['banned_at']

    # Проверка по hardware_id (если пользователь авторизован)
    if not banned and 'user_id' in session:
        user = get_user(session['user_id'])
        if user and user['hardware_id']:
            ban = db.execute('SELECT * FROM bans WHERE target_type = "hardware" AND target_value = ? AND active = 1',
                             (user['hardware_id'],)).fetchone()
            if ban:
                banned = True
                ban_reason = ban['reason']
                banned_by = ban['banned_by']
                banned_at = ban['banned_at']
        # Проверка по username
        if not banned and user:
            ban = db.execute('SELECT * FROM bans WHERE target_type = "username" AND target_value = ? AND active = 1',
                             (user['username'],)).fetchone()
            if ban:
                banned = True
                ban_reason = ban['reason']
                banned_by = ban['banned_by']
                banned_at = ban['banned_at']

    if banned:
        return render_template('banned.html', reason=ban_reason, banned_by=banned_by, banned_at=banned_at), 403

    # Проверка непрочитанных сообщений
    if 'user_id' in session:
        messages = db.execute('SELECT * FROM messages WHERE user_id = ? AND read = 0', (session['user_id'],)).fetchall()
        for msg in messages:
            flash(f"📩 Сообщение от {msg['sent_by']}: {msg['message']}", 'info')
            db.execute('UPDATE messages SET read = 1 WHERE id = ?', (msg['id'],))
        db.commit()

# ==================== МАРШРУТЫ ====================
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = get_user(session['user_id'])
    if not user:
        session.clear()
        return redirect(url_for('login'))
    return render_template('index.html', user=user, skins=SKINS)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        if user and user['password_hash'] == hash_password(password):
            session['user_id'] = user['id']
            # Обновляем hardware_id
            hw_id = get_hardware_id()
            db.execute('UPDATE users SET hardware_id = ? WHERE id = ?', (hw_id, user['id']))
            db.commit()
            return redirect(url_for('index'))
        else:
            if not user:
                # Регистрация нового пользователя
                db.execute('INSERT INTO users (username, password_hash, hardware_id) VALUES (?, ?, ?)',
                           (username, hash_password(password), get_hardware_id()))
                db.commit()
                new_user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
                session['user_id'] = new_user['id']
                return redirect(url_for('index'))
            else:
                return render_template('login.html', error='Неверный пароль')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/leaderboard')
def leaderboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    db = get_db()
    leaders = db.execute('''
        SELECT username, money, total_clicks, reached_quadrillion, reach_date
        FROM users
        ORDER BY money DESC
        LIMIT 50
    ''').fetchall()
    return render_template('leaderboard.html', leaders=leaders)

# ==================== API ДЛЯ ИГРЫ ====================
@app.route('/api/click', methods=['POST'])
def api_click():
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401
    user = get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'user not found'}), 404

    click_power = get_click_power(user['click_level'])
    new_money = user['money'] + click_power
    new_total_clicks = user['total_clicks'] + 1

    reached = user['reached_quadrillion']
    if new_money >= 1e15 and not reached:
        reached = 1
        db = get_db()
        db.execute('UPDATE users SET reach_date = ? WHERE id = ?', (datetime.now().isoformat(), user['id']))
        db.commit()

    update_user(user['id'], money=new_money, total_clicks=new_total_clicks, reached_quadrillion=reached)
    return jsonify({
        'money': new_money,
        'click_power': click_power,
        'total_clicks': new_total_clicks,
        'reached_quadrillion': bool(reached)
    })

@app.route('/api/tick', methods=['GET'])
def api_tick():
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401
    user = get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'user not found'}), 404

    income = get_autoclick_income(user['autoclick_level'])
    new_money = user['money'] + income
    new_total_clicks = user['total_clicks'] + income

    reached = user['reached_quadrillion']
    if new_money >= 1e15 and not reached:
        reached = 1
        db = get_db()
        db.execute('UPDATE users SET reach_date = ? WHERE id = ?', (datetime.now().isoformat(), user['id']))
        db.commit()

    update_user(user['id'], money=new_money, total_clicks=new_total_clicks, reached_quadrillion=reached)
    return jsonify({
        'money': new_money,
        'income': income,
        'total_clicks': new_total_clicks,
        'reached_quadrillion': bool(reached)
    })

@app.route('/api/buy_click', methods=['POST'])
def api_buy_click():
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401
    user = get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'user not found'}), 404

    level = user['click_level']
    if level >= 10000:
        return jsonify({'error': 'Максимальный уровень достигнут'}), 400

    cost = get_click_upgrade_cost(level)
    if user['money'] < cost:
        return jsonify({'error': 'Недостаточно денег'}), 400

    new_level = level + 1
    new_money = user['money'] - cost
    update_user(user['id'], money=new_money, click_level=new_level)
    return jsonify({
        'new_level': new_level,
        'new_money': new_money,
        'new_click_power': get_click_power(new_level),
        'next_cost': get_click_upgrade_cost(new_level) if new_level < 10000 else None
    })

@app.route('/api/buy_autoclick', methods=['POST'])
def api_buy_autoclick():
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401
    user = get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'user not found'}), 404

    level = user['autoclick_level']
    if level >= 100:
        return jsonify({'error': 'Максимальный уровень автокликера достигнут'}), 400

    cost = get_autoclick_upgrade_cost(level)
    if user['money'] < cost:
        return jsonify({'error': 'Недостаточно денег'}), 400

    new_level = level + 1
    new_money = user['money'] - cost
    update_user(user['id'], money=new_money, autoclick_level=new_level)
    return jsonify({
        'new_level': new_level,
        'new_money': new_money,
        'new_income': get_autoclick_income(new_level),
        'next_cost': get_autoclick_upgrade_cost(new_level) if new_level < 100 else None
    })

@app.route('/api/buy_skin', methods=['POST'])
def api_buy_skin():
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401
    user = get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'user not found'}), 404

    skin_id = int(request.json.get('skin_id', -1))
    skin = next((s for s in SKINS if s['id'] == skin_id), None)
    if not skin:
        return jsonify({'error': 'Скин не найден'}), 400

    if user['background_skin'] == skin_id:
        return jsonify({'error': 'Этот скин уже активен'}), 400

    if user['money'] < skin['price']:
        return jsonify({'error': 'Недостаточно денег'}), 400

    new_money = user['money'] - skin['price']
    update_user(user['id'], money=new_money, background_skin=skin_id)
    return jsonify({
        'new_money': new_money,
        'new_skin': skin_id,
        'skin_color': skin['color']
    })

@app.route('/api/reset', methods=['POST'])
def api_reset():
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401
    user = get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'user not found'}), 404

    update_user(user['id'], money=0, click_level=0, autoclick_level=0,
                total_clicks=0, background_skin=0, reached_quadrillion=0)
    db = get_db()
    db.execute('UPDATE users SET reach_date = NULL WHERE id = ?', (user['id'],))
    db.commit()
    return jsonify({'status': 'ok'})

# ==================== АДМИН-ПАНЕЛЬ ====================
@app.route('/admin')
def admin_panel():
    if not is_admin():
        return redirect(url_for('index'))
    return render_template('admin_panel.html')

@app.route('/admin/search')
def admin_search():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    username = request.args.get('username', '')
    if not username:
        return jsonify([])
    db = get_db()
    users = db.execute('''
        SELECT id, username, money, click_level, autoclick_level, total_clicks, hardware_id
        FROM users
        WHERE username LIKE ?
    ''', (f'%{username}%',)).fetchall()
    return jsonify([dict(user) for user in users])

@app.route('/admin/give', methods=['POST'])
def admin_give():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    data = request.json
    user_id = data.get('user_id')
    amount = float(data.get('amount', 0))
    if amount <= 0:
        return jsonify({'error': 'Сумма должна быть положительной'}), 400

    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    if not user:
        return jsonify({'error': 'Пользователь не найден'}), 404

    new_money = user['money'] + amount
    db.execute('UPDATE users SET money = ? WHERE id = ?', (new_money, user_id))
    db.execute('INSERT INTO transactions (user_id, amount, type, note) VALUES (?, ?, ?, ?)',
               (user_id, amount, 'credit', f'Admin {session["username"]} выдал деньги'))
    db.commit()
    return jsonify({'new_money': new_money, 'status': 'ok'})

@app.route('/admin/take', methods=['POST'])
def admin_take():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    data = request.json
    user_id = data.get('user_id')
    amount = float(data.get('amount', 0))
    if amount < 0:
        return jsonify({'error': 'Сумма не может быть отрицательной'}), 400

    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    if not user:
        return jsonify({'error': 'Пользователь не найден'}), 404
    if user['money'] < amount:
        return jsonify({'error': 'У пользователя недостаточно денег'}), 400

    new_money = user['money'] - amount
    db.execute('UPDATE users SET money = ? WHERE id = ?', (new_money, user_id))
    db.execute('INSERT INTO transactions (user_id, amount, type, note) VALUES (?, ?, ?, ?)',
               (user_id, -amount, 'debit', f'Admin {session["username"]} забрал деньги'))
    db.commit()
    return jsonify({'new_money': new_money, 'status': 'ok'})

@app.route('/admin/ban', methods=['POST'])
def admin_ban():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    data = request.json
    target_type = data.get('target_type')  # 'username' or 'hardware'
    target_value = data.get('target_value')
    reason = data.get('reason', 'Без причины')

    if not target_type or not target_value:
        return jsonify({'error': 'Не указан тип или значение'}), 400

    db = get_db()
    # Проверка, не забанен ли уже
    existing = db.execute('SELECT * FROM bans WHERE target_type = ? AND target_value = ? AND active = 1',
                          (target_type, target_value)).fetchone()
    if existing:
        return jsonify({'error': 'Уже забанен'}), 400

    db.execute('INSERT INTO bans (target_type, target_value, reason, banned_by) VALUES (?, ?, ?, ?)',
               (target_type, target_value, reason, session['username']))
    db.commit()
    return jsonify({'status': 'banned'})

@app.route('/admin/unban', methods=['POST'])
def admin_unban():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    data = request.json
    ban_id = data.get('ban_id')
    if not ban_id:
        return jsonify({'error': 'Не указан ID бана'}), 400
    db = get_db()
    db.execute('UPDATE bans SET active = 0 WHERE id = ?', (ban_id,))
    db.commit()
    return jsonify({'status': 'unbanned'})

@app.route('/admin/warn', methods=['POST'])
def admin_warn():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    data = request.json
    user_id = data.get('user_id')
    warning_text = data.get('warning_text', '')
    if not user_id or not warning_text:
        return jsonify({'error': 'Не указан пользователь или текст'}), 400
    db = get_db()
    db.execute('INSERT INTO warnings (user_id, warning_text, warned_by) VALUES (?, ?, ?)',
               (user_id, warning_text, session['username']))
    db.commit()
    return jsonify({'status': 'warned'})

@app.route('/admin/logs')
def admin_logs():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    user_id = request.args.get('user_id')
    if not user_id:
        return jsonify([])
    db = get_db()
    transactions = db.execute('SELECT amount, type, note, timestamp FROM transactions WHERE user_id = ? ORDER BY timestamp DESC',
                              (user_id,)).fetchall()
    warnings = db.execute('SELECT warning_text, warned_by, warned_at FROM warnings WHERE user_id = ? ORDER BY warned_at DESC',
                          (user_id,)).fetchall()
    logs = []
    for t in transactions:
        logs.append({'type': 'transaction', 'data': dict(t)})
    for w in warnings:
        logs.append({'type': 'warning', 'data': dict(w)})
    # Сортировка по времени
    logs.sort(key=lambda x: x['data'].get('timestamp') or x['data'].get('warned_at'), reverse=True)
    return jsonify(logs)

@app.route('/admin/send_message', methods=['POST'])
def admin_send_message():
    if not is_admin():
        return jsonify({'error': 'unauthorized'}), 403
    data = request.json
    user_id = data.get('user_id')
    message = data.get('message', '')
    if not user_id or not message:
        return jsonify({'error': 'Не указан пользователь или сообщение'}), 400
    db = get_db()
    db.execute('INSERT INTO messages (user_id, message, sent_by) VALUES (?, ?, ?)',
               (user_id, message, session['username']))
    db.commit()
    return jsonify({'status': 'message_sent'})

# ==================== СЕКРЕТНЫЙ ЧИТ (только для admin) ====================
@app.route('/api/cheat', methods=['POST'])
def api_cheat():
    if 'user_id' not in session:
        return jsonify({'error': 'unauthorized'}), 401
    user = get_user(session['user_id'])
    if not user:
        return jsonify({'error': 'user not found'}), 404
    if user['username'] != 'admin':
        return jsonify({'error': 'cheat only for admin'}), 403
    amount = int(request.json.get('amount', 1_000_000_000_000))
    new_money = user['money'] + amount
    db = get_db()
    db.execute('UPDATE users SET money = ? WHERE id = ?', (new_money, user['id']))
    db.execute('INSERT INTO transactions (user_id, amount, type, note) VALUES (?, ?, ?, ?)',
               (user['id'], amount, 'cheat', 'Чит-код активирован'))
    db.commit()
    return jsonify({'status': 'ok', 'new_money': new_money, 'added': amount})

# ==================== ЗАПУСК ====================
if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)