import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'super_secret_marketplace_key'

UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'Ganesh@DB', # <-- PUT YOUR MYSQL PASSWORD HERE
    'database': 'marketplace_db'
}

def get_db():
    return mysql.connector.connect(**db_config)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT p.*, u.name AS vendor_name 
        FROM products p 
        JOIN users u ON p.vendor_id = u.id 
        WHERE p.stock > 0 AND u.is_approved = TRUE
    """)
    products = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('index.html', products=products)

@app.route('/auth', methods=['GET', 'POST'])
def auth():
    if request.method == 'POST':
        action = request.form.get('action')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if action == 'register':
            name = request.form['name']
            email = request.form['email']
            password = generate_password_hash(request.form['password'])
            role = request.form['role']
            is_approved = False if role == 'vendor' else True

            try:
                cursor.execute(
                    "INSERT INTO users (name, email, password, role, is_approved) VALUES (%s, %s, %s, %s, %s)",
                    (name, email, password, role, is_approved)
                )
                conn.commit()
                flash('Registration successful! Please log in.', 'success')
            except mysql.connector.Error:
                flash('Email already exists.', 'danger')

        elif action == 'login':
            email = request.form['email']
            password = request.form['password']
            cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()

            if user and (check_password_hash(user['password'], password) or user['password'] == password):
                if not user['is_approved']:
                    flash('Your vendor account is pending Admin approval.', 'warning')
                else:
                    session['user_id'] = user['id']
                    session['name'] = user['name']
                    session['role'] = user['role']
                    
                    if user['role'] == 'admin':
                        return redirect(url_for('admin_dashboard'))
                    elif user['role'] == 'vendor':
                        return redirect(url_for('vendor_dashboard'))
                    return redirect(url_for('index'))
            else:
                flash('Invalid credentials.', 'danger')

        cursor.close()
        conn.close()
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/buy/<int:product_id>', methods=['POST'])
def buy_product(product_id):
    if session.get('role') != 'customer':
        flash('Please log in as a Customer to purchase items.', 'warning')
        return redirect(url_for('auth'))

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
    product = cursor.fetchone()

    if product and product['stock'] > 0:
        cursor.execute("INSERT INTO orders (customer_id, total_amount) VALUES (%s, %s)", 
                       (session['user_id'], product['price']))
        order_id = cursor.lastrowid
        cursor.execute("INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (%s, %s, 1, %s)", 
                       (order_id, product_id, product['price']))
        cursor.execute("UPDATE products SET stock = stock - 1 WHERE id = %s", (product_id,))
        conn.commit()
        flash(f"Successfully purchased {product['name']}!", 'success')
    
    cursor.close()
    conn.close()
    return redirect(url_for('index'))

@app.route('/vendor', methods=['GET', 'POST'])
def vendor_dashboard():
    if session.get('role') != 'vendor':
        return redirect(url_for('auth'))

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        name = request.form['name']
        desc = request.form['description']
        price = request.form['price']
        stock = request.form['stock']
        
        file = request.files.get('product_image')
        filename = 'default.png'
        if file and file.filename != '' and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        cursor.execute(
            """INSERT INTO products (vendor_id, name, description, price, stock, image_filename) 
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (session['user_id'], name, desc, price, stock, filename)
        )
        conn.commit()
        flash('Product listed successfully!', 'success')

    cursor.execute("SELECT * FROM products WHERE vendor_id = %s", (session['user_id'],))
    my_products = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('vendor_dashboard.html', products=my_products)

@app.route('/admin')
def admin_dashboard():
    if session.get('role') != 'admin':
        return redirect(url_for('auth'))

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT id, name, email, role, is_approved FROM users WHERE role != 'admin'")
    users = cursor.fetchall()
    cursor.execute("SELECT o.id, u.name AS customer, o.total_amount, o.order_date FROM orders o JOIN users u ON o.customer_id = u.id")
    orders = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('admin_dashboard.html', users=users, orders=orders)

@app.route('/admin/approve/<int:user_id>')
def approve_vendor(user_id):
    if session.get('role') == 'admin':
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET is_approved = TRUE WHERE id = %s", (user_id,))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Vendor approved!', 'success')
    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    app.run(debug=True)