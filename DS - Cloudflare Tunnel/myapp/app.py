import os
import datetime
import sqlite3
import json
import glob
import secrets
from flask import Flask, request, session, redirect, url_for, render_template, jsonify, g, send_from_directory, make_response
from werkzeug.utils import secure_filename

app = Flask(__name__)

# ---------- 固定 secret_key ----------
app.secret_key = 'my-super-secret-key-2025-do-not-share'

# ---------- 配置 Session ----------
app.config['PERMANENT_SESSION_LIFETIME'] = datetime.timedelta(days=30)
app.config['SESSION_COOKIE_MAX_AGE'] = 30 * 24 * 3600
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = False

app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
ALLOWED_MUSIC_EXTENSIONS = {'mp3', 'wav', 'ogg', 'm4a'}

# ---------- 项目根目录 ----------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MUSIC_FOLDER = os.path.join(BASE_DIR, 'static', 'music')
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
SOUNDS_FOLDER = os.path.join(BASE_DIR, 'static', 'sounds')
SETTINGS_FOLDER = os.path.join(BASE_DIR, 'static', 'settings')
INSTANCE_FOLDER = os.path.join(BASE_DIR, 'instance')
TOKEN_FILE = os.path.join(BASE_DIR, 'static', 'remember_tokens.json')

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(MUSIC_FOLDER, exist_ok=True)
os.makedirs(SETTINGS_FOLDER, exist_ok=True)
os.makedirs(SOUNDS_FOLDER, exist_ok=True)
os.makedirs(INSTANCE_FOLDER, exist_ok=True)

# ==================== 用户数据 ====================
USER_FILE = os.path.join(BASE_DIR, 'static', 'am.txt')

def load_users():
    users = {}
    if not os.path.exists(USER_FILE):
        with open(USER_FILE, 'w', encoding='utf-8') as f:
            pass
        return users
    with open(USER_FILE, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(':')
            try:
                if len(parts) >= 4:
                    username, password, gender, avatar = parts[0], parts[1], parts[2], parts[3]
                elif len(parts) == 3:
                    username, password, gender = parts
                    avatar = 'default.png'
                else:
                    continue
                users[username] = {
                    'password': password,
                    'gender': gender,
                    'avatar': avatar
                }
            except:
                continue
    return users

def save_users(users):
    with open(USER_FILE, 'w', encoding='utf-8') as f:
        for username, info in users.items():
            avatar = info.get('avatar', 'default.png')
            line = f"{username}:{info['password']}:{info['gender']}:{avatar}\n"
            f.write(line)

# ==================== SQLite ====================
DB_PATH = os.path.join(INSTANCE_FOLDER, 'app.db')

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(error):
    if 'db' in g:
        g.db.close()

def init_db():
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS private_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT NOT NULL,
            receiver TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS user_community_read (
            username TEXT PRIMARY KEY,
            last_read_id INTEGER DEFAULT 0
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS user_private_read (
            username TEXT,
            other_user TEXT,
            last_read_id INTEGER DEFAULT 0,
            PRIMARY KEY (username, other_user)
        )
    ''')
    db.commit()

with app.app_context():
    init_db()

# ==================== Token 管理 ====================
def load_tokens():
    if not os.path.exists(TOKEN_FILE):
        return {}
    with open(TOKEN_FILE, 'r', encoding='utf-8') as f:
        try:
            return json.load(f)
        except:
            return {}

def save_tokens(tokens):
    with open(TOKEN_FILE, 'w', encoding='utf-8') as f:
        json.dump(tokens, f, ensure_ascii=False, indent=2)

def generate_token(username):
    tokens = load_tokens()
    # 删除旧 token
    for key, val in list(tokens.items()):
        if val.get('username') == username:
            del tokens[key]
    token = secrets.token_urlsafe(32)
    tokens[token] = {
        'username': username,
        'created': datetime.datetime.now().isoformat()
    }
    save_tokens(tokens)
    return token

def validate_token(token):
    tokens = load_tokens()
    if token not in tokens:
        return None
    info = tokens[token]
    created = datetime.datetime.fromisoformat(info['created'])
    if (datetime.datetime.now() - created) > datetime.timedelta(days=30):
        del tokens[token]
        save_tokens(tokens)
        return None
    return info['username']

def delete_token(token):
    tokens = load_tokens()
    if token in tokens:
        del tokens[token]
        save_tokens(tokens)

# ==================== 辅助函数 ====================
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def allowed_music_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_MUSIC_EXTENSIONS

def get_real_ip():
    forwarded = request.headers.get('X-Forwarded-For')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.remote_addr

def log_action(username, action, ip=None):
    print(f"[LOG] {username} - {action} - {ip or get_real_ip()}")

# ==================== 在线用户 ====================
online_users = {}

def get_online_users():
    now = datetime.datetime.now()
    timeout = datetime.timedelta(minutes=5)
    to_remove = [u for u, t in online_users.items() if now - t > timeout]
    for u in to_remove:
        del online_users[u]
    if 'username' in session:
        online_users[session['username']] = now
    return list(online_users.keys())

def is_online(username):
    return username in online_users

# ==================== 音乐播放列表 ====================
def load_playlist():
    extensions = ('*.mp3', '*.wav', '*.ogg', '*.m4a')
    files = []
    for ext in extensions:
        files.extend(glob.glob(os.path.join(MUSIC_FOLDER, ext)))
    playlist = []
    for f in files:
        basename = os.path.basename(f)
        name = os.path.splitext(basename)[0]
        playlist.append({
            'name': name,
            'file': basename,
            'uploader': 'system'
        })
    return playlist

# ==================== 用户设置 ====================
def load_settings(username):
    filepath = os.path.join(SETTINGS_FOLDER, f'{username}.json')
    default = {
        'notify_total': True,
        'notify_community': True,
        'notify_private': True,
        'notify_sound': 'default',
        'notify_type': 'both',
        'dot_color': '#ff4444'
    }
    if not os.path.exists(filepath):
        return default
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
        for key in default:
            if key not in data:
                data[key] = default[key]
        return data

def save_settings(username, settings):
    filepath = os.path.join(SETTINGS_FOLDER, f'{username}.json')
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)

# ==================== 自动登录中间件 ====================
@app.before_request
def check_remember_token():
    if 'username' in session:
        return
    if request.endpoint in ['login', 'register', 'static']:
        return
    token = request.cookies.get('remember_token')
    if token:
        username = validate_token(token)
        if username:
            session.permanent = True
            session['username'] = username
            online_users[username] = datetime.datetime.now()
            # 刷新 token 有效期
            tokens = load_tokens()
            if token in tokens:
                tokens[token]['created'] = datetime.datetime.now().isoformat()
                save_tokens(tokens)

# ==================== 路由 ====================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        users = load_users()
        if username in users and users[username]['password'] == password:
            session.permanent = True
            session['username'] = username
            token = generate_token(username)
            resp = make_response(redirect(url_for('index')))
            resp.set_cookie('remember_token', token, max_age=30*24*3600, httponly=True, secure=False)
            return resp
        else:
            return render_template('login.html', error='用户名或密码错误')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        gender = request.form.get('gender', '保密')
        users = load_users()
        if username in users:
            return render_template('register.html', error='用户名已存在')
        users[username] = {
            'password': password,
            'gender': gender,
            'avatar': 'default.png'
        }
        save_users(users)
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    if 'username' in session:
        online_users.pop(session['username'], None)
        session.pop('username', None)
    token = request.cookies.get('remember_token')
    if token:
        delete_token(token)
    resp = make_response(redirect(url_for('login')))
    resp.set_cookie('remember_token', '', max_age=0)
    return resp

@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    users = load_users()
    user = users.get(session['username'])
    if not user:
        session.pop('username', None)
        return redirect(url_for('login'))
    settings = load_settings(session['username'])
    return render_template('index.html', user=user, playlist=load_playlist(), settings=settings)

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'username' not in session:
        return redirect(url_for('login'))
    users = load_users()
    user = users.get(session['username'])
    if not user:
        session.pop('username', None)
        return redirect(url_for('login'))
    if request.method == 'POST':
        gender = request.form.get('gender')
        file = request.files.get('avatar')
        filename = None
        if file and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            filename = f"{session['username']}_{int(datetime.datetime.now().timestamp())}.{ext}"
            file.save(os.path.join(UPLOAD_FOLDER, filename))
            old_avatar = user.get('avatar')
            if old_avatar and old_avatar != 'default.png':
                try:
                    os.remove(os.path.join(UPLOAD_FOLDER, old_avatar))
                except:
                    pass
        if filename:
            user['avatar'] = filename
        if gender:
            user['gender'] = gender
        users[session['username']] = user
        save_users(users)
        return redirect(url_for('profile'))
    settings = load_settings(session['username'])
    return render_template('profile.html', user=user, playlist=load_playlist(), settings=settings)

@app.route('/upload', methods=['POST'])
def upload():
    if 'username' not in session:
        return jsonify({'status': 'error', 'msg': '未登录'}), 401
    file = request.files.get('file')
    if not file or not allowed_file(file.filename):
        return jsonify({'status': 'error', 'msg': '无效文件'}), 400
    filename = secure_filename(file.filename)
    timestamp = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
    newname = f"{session['username']}_{timestamp}_{filename}"
    file.save(os.path.join(UPLOAD_FOLDER, newname))
    log_action(session['username'], f'上传了图片 {newname}')
    return jsonify({'status': 'success', 'filename': newname})

@app.route('/upload_ip', methods=['POST'])
def upload_ip():
    if 'username' not in session:
        return jsonify({'status': 'error', 'msg': '未登录'}), 401
    ip = get_real_ip()
    username = session['username']
    try:
        with open(os.path.join(BASE_DIR, 'static', 'ip_log.txt'), 'a', encoding='utf-8') as f:
            f.write(f"{datetime.datetime.now().isoformat()} - {username} - {ip}\n")
        return jsonify({'status': 'success', 'ip': ip})
    except Exception as e:
        return jsonify({'status': 'error', 'msg': str(e)}), 500

@app.route('/community')
def community():
    if 'username' not in session:
        return redirect(url_for('login'))
    db = get_db()
    last_msg = db.execute('SELECT MAX(id) as max_id FROM messages').fetchone()
    max_id = last_msg['max_id'] if last_msg and last_msg['max_id'] else 0
    db.execute('INSERT OR REPLACE INTO user_community_read (username, last_read_id) VALUES (?, ?)',
               (session['username'], max_id))
    db.commit()
    settings = load_settings(session['username'])
    return render_template('community.html', playlist=load_playlist(), settings=settings)

@app.route('/api/messages', methods=['GET'])
def get_messages():
    db = get_db()
    rows = db.execute('SELECT id, username, content, timestamp FROM messages ORDER BY id DESC LIMIT 100').fetchall()
    messages = [{'id': r['id'], 'username': r['username'], 'content': r['content'], 'time': r['timestamp']} for r in reversed(rows)]
    return jsonify(messages)

@app.route('/api/send_message', methods=['POST'])
def send_message():
    if 'username' not in session:
        return jsonify({'status': 'error', 'msg': '未登录'}), 401
    content = request.json.get('content', '').strip()
    if not content:
        return jsonify({'status': 'error', 'msg': '内容为空'}), 400
    db = get_db()
    db.execute('INSERT INTO messages (username, content) VALUES (?, ?)', (session['username'], content))
    db.commit()
    return jsonify({'status': 'success'})

@app.route('/api/community_new_count')
def community_new_count():
    if 'username' not in session:
        return jsonify({'count': 0})
    db = get_db()
    row = db.execute('SELECT last_read_id FROM user_community_read WHERE username = ?', (session['username'],)).fetchone()
    last_id = row['last_read_id'] if row else 0
    max_row = db.execute('SELECT MAX(id) as max_id FROM messages').fetchone()
    max_id = max_row['max_id'] if max_row and max_row['max_id'] else 0
    count = max_id - last_id
    return jsonify({'count': count if count > 0 else 0})

@app.route('/users')
def users_list():
    if 'username' not in session:
        return redirect(url_for('login'))
    all_users = load_users()
    online_list = get_online_users()
    user_list = []
    for name, info in all_users.items():
        if name == session['username']:
            continue
        user_list.append({
            'username': name,
            'gender': info['gender'],
            'avatar': info['avatar'],
            'online': name in online_list
        })
    settings = load_settings(session['username'])
    return render_template('users.html', users=user_list, playlist=load_playlist(), settings=settings)

@app.route('/chat/<receiver>')
def private_chat(receiver):
    if 'username' not in session:
        return redirect(url_for('login'))
    users = load_users()
    if receiver not in users:
        return redirect(url_for('users_list'))
    db = get_db()
    last_msg = db.execute('SELECT MAX(id) as max_id FROM private_messages WHERE (sender = ? AND receiver = ?) OR (sender = ? AND receiver = ?)',
                          (receiver, session['username'], session['username'], receiver)).fetchone()
    max_id = last_msg['max_id'] if last_msg and last_msg['max_id'] else 0
    db.execute('INSERT OR REPLACE INTO user_private_read (username, other_user, last_read_id) VALUES (?, ?, ?)',
               (session['username'], receiver, max_id))
    db.commit()
    settings = load_settings(session['username'])
    return render_template('chat_private.html', receiver=receiver, playlist=load_playlist(), settings=settings)

@app.route('/api/private_messages/<receiver>', methods=['GET'])
def get_private_messages(receiver):
    if 'username' not in session:
        return jsonify({'status': 'error', 'msg': '未登录'}), 401
    sender = session['username']
    db = get_db()
    rows = db.execute('''
        SELECT id, sender, receiver, content, timestamp FROM private_messages
        WHERE (sender = ? AND receiver = ?) OR (sender = ? AND receiver = ?)
        ORDER BY id ASC LIMIT 100
    ''', (sender, receiver, receiver, sender)).fetchall()
    messages = [{'id': r['id'], 'sender': r['sender'], 'receiver': r['receiver'], 'content': r['content'], 'time': r['timestamp']} for r in rows]
    return jsonify(messages)

@app.route('/api/send_private', methods=['POST'])
def send_private():
    if 'username' not in session:
        return jsonify({'status': 'error', 'msg': '未登录'}), 401
    data = request.json
    receiver = data.get('receiver')
    content = data.get('content', '').strip()
    if not receiver or not content:
        return jsonify({'status': 'error', 'msg': '参数不足'}), 400
    sender = session['username']
    db = get_db()
    db.execute('INSERT INTO private_messages (sender, receiver, content) VALUES (?, ?, ?)',
               (sender, receiver, content))
    db.commit()
    return jsonify({'status': 'success'})

@app.route('/api/private_unread_count')
def private_unread_count():
    if 'username' not in session:
        return jsonify({'count': 0})
    db = get_db()
    rows = db.execute('''
        SELECT sender, MAX(id) as max_id FROM private_messages
        WHERE receiver = ? AND sender != ?
        GROUP BY sender
    ''', (session['username'], session['username'])).fetchall()
    total_unread = 0
    for row in rows:
        sender = row['sender']
        last_read = db.execute('SELECT last_read_id FROM user_private_read WHERE username = ? AND other_user = ?',
                               (session['username'], sender)).fetchone()
        last_id = last_read['last_read_id'] if last_read else 0
        if row['max_id'] > last_id:
            total_unread += row['max_id'] - last_id
    return jsonify({'count': total_unread})

@app.route('/api/online_users')
def api_online_users():
    users = get_online_users()
    return jsonify({'count': len(users), 'users': users})

# ==================== 音乐 API ====================
@app.route('/api/music_list')
def music_list():
    return jsonify(load_playlist())

@app.route('/upload_music', methods=['POST'])
def upload_music():
    if 'username' not in session:
        return jsonify({'status': 'error', 'msg': '未登录'}), 401
    file = request.files.get('file')
    if not file or not allowed_music_file(file.filename):
        return jsonify({'status': 'error', 'msg': '不支持的格式'}), 400
    raw_filename = file.filename.replace('\\', '/').split('/')[-1]
    filename = raw_filename
    file.save(os.path.join(MUSIC_FOLDER, filename))
    return jsonify({'status': 'success', 'file': filename})

# ==================== 设置路由 ====================
@app.route('/settings', methods=['GET', 'POST'])
def settings():
    if 'username' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        settings_data = {
            'notify_total': request.form.get('notify_total') == 'on',
            'notify_community': request.form.get('notify_community') == 'on',
            'notify_private': request.form.get('notify_private') == 'on',
            'notify_sound': request.form.get('notify_sound', 'default'),
            'notify_type': request.form.get('notify_type', 'both'),
            'dot_color': request.form.get('dot_color', '#ff4444')
        }
        save_settings(session['username'], settings_data)
        return redirect(url_for('settings'))
    settings_data = load_settings(session['username'])
    return render_template('settings.html', settings=settings_data, playlist=load_playlist())

# ==================== 工具 ====================
@app.route('/ip_tool')
def ip_tool():
    return redirect('https://www.ip66.net/')

@app.route('/location')
def location():
    return redirect('https://lbsyun.baidu.com/jsdemo/demo/yLngLatLocation.htm')

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

@app.route('/static/music/<filename>')
def music_file(filename):
    return send_from_directory(MUSIC_FOLDER, filename)

# ==================== 启动 ====================
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000, debug=True)