from flask import Flask, render_template, request, jsonify, send_from_directory
from datetime import datetime, timedelta
import qrcode
from io import BytesIO
import base64
import requests
import time
import random
import os
from bakong_khqr import KHQR
import json
from functools import wraps

app = Flask(__name__)

# Bakong API setup
api_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJkYXRhIjp7ImlkIjoiMmEyMDE3MzUxMGU4NDZhMiJ9LCJpYXQiOjE3NTk3MjIzNjAsImV4cCI6MTc2NzQ5ODM2MH0._d3PWPYi-N_mPyt-Ntxj5qbtHghOdtZhka2LbdJlKRw"
khqr = KHQR(api_token)
current_transactions = {}

# KHPay API configuration
KHPAY_BASE_URL = 'https://khpay.site/api/v1/bakong'
KHPAY_API_KEY = 'ak_426c2edff5069c4a08aa25e8b9398bc47d476bea73fef0df'  # <--- ជំនួសដោយ API Key ពិត!
KHPAY_HEADERS = {
    'Authorization': f'Bearer {KHPAY_API_KEY}',
    'Content-Type': 'application/json'
}

# Data Store API configuration
DATA_STORE_URL = 'https://mengtopup.shop'

# Admin authentication decorator
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        password = request.args.get('pass')
        if password != "1516Coolb":
            return "Unauthorized", 401
        return f(*args, **kwargs)
    return decorated_function

# Load transactions from data store API
def load_transactions():
    try:
        response = requests.get(f'{DATA_STORE_URL}/transactions?store=mengtopup', timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        return {"pending": [], "expired": [], "completed": []}

# Save transactions to data store API
def save_transactions(transactions):
    try:
        response = requests.post(f'{DATA_STORE_URL}/transactions?store=mengtopup', 
                               json=transactions, timeout=5)
        response.raise_for_status()
        return response.json().get('success', False)
    except requests.RequestException:
        return False

# Add a single transaction to data store
def add_transaction_to_store(transaction_data, status):
    try:
        response = requests.post(f'{DATA_STORE_URL}/transactions?store=mengtopup/add', 
                               json={
                                   'status': status,
                                   'transaction': transaction_data
                               }, timeout=5)
        return response.status_code == 200
    except requests.RequestException:
        return False

# Load packages from data store API
def load_packages():
    try:
        response = requests.get(f'{DATA_STORE_URL}/packages?store=mengtopup', timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        # Return default packages if API is unavailable
        return {
            "ml": [], "ff": [], "pubg": [], "hok": [], "bloodstrike": [], "mcgg": [], "mlph": [],
            "ml_special_offers": [], "ff_special_offers": [], "pubg_special_offers": [],
            "hok_special_offers": [], "bloodstrike_special_offers": [], "mcgg_special_offers": [], "mlph_special_offers": []
        }

# ---------- Admin Routes ----------

@app.route('/admin')
@admin_required
def admin_panel():
    status_filter = request.args.get('status', 'pending')
    search_query = request.args.get('search', '').lower()
    
    transactions = load_transactions()
    filtered = transactions.get(status_filter, [])
    
    if search_query:
        filtered = [t for t in filtered if (
            search_query in t.get('transaction_id', '').lower() or
            search_query in t.get('player_id', '').lower() or
            search_query in t.get('zone_id', '').lower() or
            search_query in t.get('package', '').lower() or
            search_query in t.get('game_type', '').lower()
        )]
    
    return render_template('admin.html', 
                         transactions=filtered,
                         current_status=status_filter,
                         search_query=search_query)

@app.route('/admin/packages')
@admin_required
def admin_packages():
    """Admin endpoint for managing regular packages"""
    try:
        packages = load_packages()
    except Exception as e:
        app.logger.error(f"Error loading packages: {str(e)}")
        packages = {
            "ml": [], "ff": [], "pubg": [], "hok": [],
            "bloodstrike": [], "mcgg": [], "mlph": []
        }
    
    for game_type in ['ml', 'ff', 'pubg', 'hok', 'bloodstrike', 'mcgg', 'mlph']:
        if not isinstance(packages.get(game_type, []), list):
            packages[game_type] = []
    
    return render_template('admin_packages.html', 
                         ml_packages=packages.get('ml', []),
                         ff_packages=packages.get('ff', []),
                         pubg_packages=packages.get('pubg', []),
                         hok_packages=packages.get('hok', []),
                         bloodstrike_packages=packages.get('bloodstrike', []),
                         mcgg_packages=packages.get('mcgg', []),
                         mlph_packages=packages.get('mlph', []))

@app.route('/admin/special_offers')
@admin_required
def admin_special_offers():
    """Admin endpoint for managing special offers"""
    try:
        packages = load_packages()
    except Exception as e:
        app.logger.error(f"Error loading special offers: {str(e)}")
        packages = {
            "ml_special_offers": [], "ff_special_offers": [], "pubg_special_offers": [],
            "hok_special_offers": [], "bloodstrike_special_offers": [],
            "mcgg_special_offers": [], "mlph_special_offers": []
        }
    
    for game_type in ['ml', 'ff', 'pubg', 'hok', 'bloodstrike', 'mcgg', 'mlph']:
        offer_key = f"{game_type}_special_offers"
        if not isinstance(packages.get(offer_key, []), list):
            packages[offer_key] = []
    
    return render_template('admin_special_offers.html',
        ml_offers=packages.get("ml_special_offers", []),
        ff_offers=packages.get("ff_special_offers", []),
        pubg_offers=packages.get("pubg_special_offers", []),
        hok_offers=packages.get("hok_special_offers", []),
        bloodstrike_offers=packages.get("bloodstrike_special_offers", []),
        mcgg_offers=packages.get("mcgg_special_offers", []),
        mlph_offers=packages.get("mlph_special_offers", [])
    )

@app.route('/admin/update_package', methods=['POST'])
@admin_required
def update_package():
    try:
        data = request.get_json() or request.form
        game_type = data.get('game_type')
        package_name = data.get('package_name')
        new_price = data.get('new_price')

        if not all([game_type, package_name, new_price]):
            return jsonify({'error': 'Missing required fields'}), 400

        try:
            new_price = float(new_price)
        except ValueError:
            return jsonify({'error': 'Price must be a number'}), 400

        response = requests.post(f'{DATA_STORE_URL}/packages/update?store=mengtopup', 
                               json={
                                   'game_type': game_type,
                                   'package_name': package_name,
                                   'new_price': new_price,
                                   'is_special_offer': False
                               }, timeout=5)
        
        if response.status_code == 200:
            return jsonify({'success': True, 'new_price': new_price})
        else:
            return jsonify({'error': 'Failed to update package'}), 500

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/admin/update_special_offer', methods=['POST'])
@admin_required
def update_special_offer():
    try:
        data = request.get_json() or request.form
        game_type = data.get('game_type')
        offer_name = data.get('offer_name')
        new_price = data.get('new_price')

        if not all([game_type, offer_name, new_price]):
            return jsonify({'error': 'Missing required fields'}), 400

        try:
            new_price = float(new_price)
        except ValueError:
            return jsonify({'error': 'Price must be a number'}), 400

        response = requests.post(f'{DATA_STORE_URL}/packages/update?store=mengtopup', 
                               json={
                                   'game_type': game_type,
                                   'package_name': offer_name,
                                   'new_price': new_price,
                                   'is_special_offer': True
                               }, timeout=5)
        
        if response.status_code == 200:
            return jsonify({'success': True, 'new_price': new_price})
        else:
            return jsonify({'error': 'Failed to update special offer'}), 500

    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ---------- Template Filters ----------

@app.template_filter('datetimeformat')
def datetimeformat(value, format='%Y-%m-%d %H:%M:%S'):
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.strftime(format)

# ---------- Static & Main Routes ----------

os.makedirs('static/images', exist_ok=True)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/mobile-legends')
def mobile_legend():
    return render_template('index.html')

@app.route('/free-fire')
def free_fire():
    return render_template('index.html')

@app.route('/pubg-mobile')
def pubg_mobile():
    return render_template('index.html')

@app.route('/honor-of-kings')
def honor_of_kings():
    return render_template('index.html')

@app.route('/blood-strike')
def blood_strike():
    return render_template('index.html')

@app.route('/magic-chess-go-go')
def magic_chess_go_go():
    return render_template('index.html')

@app.route('/mobile-legend')
def mobile_legend_ph():
    return render_template('index.html')

@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

@app.route('/transactions')
def transactions_page():
    return render_template('transactions.html')

@app.route('/api/transactions')
def api_transactions():
    try:
        transactions = load_transactions()
        all_txns = []
        for status in ['pending', 'completed', 'expired']:
            for txn in transactions.get(status, []):
                txn['status'] = status
                all_txns.append(txn)
        all_txns.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        return jsonify({'success': True, 'transactions': all_txns})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/get_packages')
def get_packages():
    try:
        packages = load_packages()
        required_keys = [
            'ml', 'ff', 'pubg', 'hok', 'bloodstrike', 'mcgg', 'mlph',
            'ml_special_offers', 'ff_special_offers', 'pubg_special_offers',
            'hok_special_offers', 'bloodstrike_special_offers', 'mcgg_special_offers', 'mlph_special_offers'
        ]
        for key in required_keys:
            if key not in packages:
                packages[key] = []
        return jsonify(packages)
    except Exception as e:
        print(f"Error loading packages: {str(e)}")
        return jsonify({
            "ml": [], "ff": [], "pubg": [], "hok": [], "bloodstrike": [], "mcgg": [],
            "ml_special_offers": [], "ff_special_offers": [], "pubg_special_offers": [],
            "hok_special_offers": [], "bloodstrike_special_offers": [], "mcgg_special_offers": [],
            "mlph_special_offers": [], "error": str(e)
        }), 500

# ---------- Payment Routes (NEW KHPay LOGIC) ----------

@app.route('/generate_qr', methods=['POST'])
def generate_qr():
    try:
        amount = float(request.form['amount'])
        player_id = request.form.get('player_id', '')
        zone_id = request.form.get('zone_id', '0')
        package = request.form.get('package', '')
        game_type = request.form.get('game_type', 'ml')

        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than 0'}), 400
        if amount > 10000:
            return jsonify({'error': 'Maximum amount is $10,000'}), 400

        # Verify package exists and price matches
        packages = load_packages()
        valid_package = False
        valid_price = False
        
        for pkg in packages.get(game_type, []):
            if pkg.get('name') == package:
                valid_package = True
                if float(pkg.get('price', 0)) == amount:
                    valid_price = True
                break
        
        if not valid_package:
            for offer in packages.get(f"{game_type}_special_offers", []):
                if offer.get('name') == package:
                    valid_package = True
                    if float(offer.get('price', 0)) == amount:
                        valid_price = True
                    break

        if not valid_package:
            return jsonify({'error': 'Invalid package selected'}), 400
        if not valid_price:
            return jsonify({'error': 'Package price does not match selected amount'}), 400

        # Generate transaction ID with milliseconds
        transaction_id = f"TRX{int(time.time() * 1000)}"
        
        # Create QR data with bill_number as note for KHPay
        qr_data = khqr.create_qr(
            bank_account='meng_topup@aclb',
            merchant_name='Meng Topup',
            merchant_city='Phnom Penh',
            amount=amount,
            currency='USD',
            store_label='MShop',
            phone_number='855976666666',
            bill_number=f'Order {transaction_id}',
            terminal_label='Cashier-01',
            static=False
        )
        
        # Generate QR image
        qr_img = qrcode.make(qr_data)
        img_io = BytesIO()
        qr_img.save(img_io, 'PNG')
        img_io.seek(0)
        qr_base64 = base64.b64encode(img_io.getvalue()).decode('utf-8')
        
        # Store current transaction (without md5_hash)
        expiry = datetime.now() + timedelta(minutes=3)
        current_transactions[transaction_id] = {
            'amount': amount,
            'expiry': expiry.isoformat(),
            'player_id': player_id,
            'zone_id': zone_id,
            'package': package,
            'game_type': game_type
        }
        
        # Optional: KHPay Deep Link
        deeplink = None
        try:
            r = requests.post(f'{KHPAY_BASE_URL}/deeplink', headers=KHPAY_HEADERS, json={
                'qr': qr_data,
                'callback': 'https://yourdomain.com/paid',
                'app_name': 'Meng Topup'
            }, timeout=5)
            if r.status_code == 200:
                deeplink = r.json().get('data', {}).get('deeplink')
        except:
            pass
        
        return jsonify({
            'success': True,
            'qr_image': qr_base64,
            'transaction_id': transaction_id,
            'amount': amount,
            'expiry': expiry.isoformat(),
            'deeplink': deeplink
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/check_payment', methods=['POST'])
def check_payment():
    try:
        transaction_id = request.form['transaction_id']
        
        # Check already completed in data store
        transactions = load_transactions()
        completed_transactions = [t for t in transactions['completed'] if t['transaction_id'] == transaction_id]
        if completed_transactions:
            completed_txn = completed_transactions[0]
            return jsonify({
                'status': 'COMPLETED',
                'message': f'Payment of ${completed_txn["amount"]:.2f} was already processed!',
                'amount': completed_txn["amount"],
                'final': True
            })
        
        if transaction_id not in current_transactions:
            return jsonify({'error': 'Invalid transaction ID'}), 400
            
        transaction = current_transactions[transaction_id]
        
        # Check expiry
        if datetime.now() > datetime.fromisoformat(transaction['expiry']):
            if not any(t['transaction_id'] == transaction_id for t in transactions['expired']):
                transactions['expired'].append({
                    **transaction,
                    'transaction_id': transaction_id,
                    'status': 'expired',
                    'timestamp': datetime.now().isoformat()
                })
                save_transactions(transactions)
            return jsonify({'status': 'EXPIRED', 'message': 'QR ផុតកំណត់', 'final': True})
        
        # ----- KHPay Payment Check -----
        note = f"Order {transaction_id}"
        response = requests.get(
            f'{KHPAY_BASE_URL}/transactions?limit=50',
            headers=KHPAY_HEADERS,
            timeout=5
        )
        
        if response.status_code != 200:
            return jsonify({'status': 'ERROR', 'message': 'Failed to fetch transactions', 'final': False})
        
        txn_list = response.json().get('data', [])
        
        # Match by note
        matched = None
        for t in txn_list:
            if t.get('note') == note:
                matched = t
                break
        
        if matched:
            status = matched.get('status', '').lower()
            if status == 'paid':
                amount = transaction['amount']
                
                # Move to completed
                completed_transaction = {
                    **transaction,
                    'transaction_id': transaction_id,
                    'status': 'completed',
                    'timestamp': datetime.now().isoformat(),
                    'telegram_sent': False
                }
                transactions['completed'].append(completed_transaction)
                transactions['pending'] = [t for t in transactions['pending'] 
                                         if t['transaction_id'] != transaction_id]
                save_transactions(transactions)
                
                send_to_telegram(completed_transaction)
                
                for t in transactions['completed']:
                    if t['transaction_id'] == transaction_id:
                        t['telegram_sent'] = True
                save_transactions(transactions)
                
                del current_transactions[transaction_id]
                
                return jsonify({
                    'status': 'PAID',
                    'message': f'Payment of ${amount:.2f} បានទទួល!',
                    'amount': amount,
                    'final': True
                })
            elif status == 'pending':
                return jsonify({'status': 'UNPAID', 'message': 'មិនទាន់ទូទាត់', 'final': False})
            else:
                return jsonify({'status': 'EXPIRED', 'message': 'ប្រតិបត្តិការបរាជ័យ', 'final': True})
        else:
            return jsonify({'status': 'UNPAID', 'message': 'មិនទាន់ទូទាត់', 'final': False})
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ---------- Telegram Notification ----------

def send_to_telegram(transaction):
    invoice_number = f"INVNO-S{datetime.now().strftime('%Y%m%d%H%M')}"
    game_type = transaction.get('game_type', 'ml')
    package_name = transaction.get('package', '')
    
    try:
        packages_data = load_packages()
    except Exception:
        packages_data = {}
    
    package_id = "UNKNOWN"
    for pkg in packages_data.get(game_type, []):
        if pkg.get('name') == package_name:
            package_id = pkg.get('package_id', package_name)
            break
    else:
        for pkg in packages_data.get(f"{game_type}_special_offers", []):
            if pkg.get('name') == package_name:
                package_id = pkg.get('package_id', package_name)
                break
    
    # Format command per game
    if game_type == 'ff':
        process_chat_id = '-1003284732983'
        process_text = f"ff {transaction['player_id']} {package_name}"
    elif game_type == 'bloodstrike':
        process_chat_id = '-1003284732983'
        process_text = f"bloodstrike {transaction['player_id']} 0000 {package_name}"
    elif game_type == 'pubg':
        process_chat_id = '-1003284732983'
        process_text = f"pubg {transaction['player_id']} 0000 {package_name}"
    elif game_type == 'hok':
        process_chat_id = '-1003284732983'
        process_text = f"hok {transaction['player_id']} 0000 {package_name}"
    elif game_type == 'mcgg':
        process_chat_id = '-1003284732983'
        process_text = f"magicchess {transaction['player_id']} {transaction['zone_id']} {package_name}"
    elif game_type == 'mlph':
        process_chat_id = '-1003284732983'
        process_text = f"mlbbph {transaction['player_id']} {transaction['zone_id']} {package_name}"
    else:  # ml
        process_chat_id = '-1003284732983'
        process_text = f"mlbb {transaction['player_id']} {transaction['zone_id']} {package_name}"
    
    invoice_text = (
        "Payment Successful\n"
        f"📄 Invoice: {invoice_number}\n"
        f"👤 Player ID: {transaction['player_id']}\n"
        f"🌐 Zone ID: {transaction['zone_id']}\n"
        f"🎮 Package: {package_name} (ID: {package_id})\n"
        f"💵 Amount: ${float(transaction['amount']):.2f}\n"
        f"📅 Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )
    
    try:
        requests.post(
            'https://api.telegram.org/bot8441360171:AAF9SBXX7GJq9Th7cJLjT0YW-bRKq9SIRJs/sendMessage',
            json={'chat_id': process_chat_id, 'text': process_text},
            timeout=5
        )
        requests.post(
            'https://api.telegram.org/bot8441360171:AAF9SBXX7GJq9Th7cJLjT0YW-bRKq9SIRJs/sendMessage',
            json={'chat_id': '-1003157989347', 'text': invoice_text, 'parse_mode': 'Markdown'},
            timeout=5
        )
        return invoice_number
    except Exception as e:
        print(f"Error sending to Telegram: {e}")
        return None

if __name__ == '__main__':
    app.run()
