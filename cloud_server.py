import os
import time
import json
import uuid
import base64
import requests as http_requests
from flask import Flask, request, jsonify

# Crypto Setup
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

# ── CONFIG ──────────────────────────────────────────────────────────
PRIVATE_KEY_STR = os.environ.get("PRIVATE_KEY_PEM", "")
# Handle newlines if passed as literal \n in environment variables
PRIVATE_KEY_STR = PRIVATE_KEY_STR.replace('\\n', '\n')
PRIVATE_KEY_PEM = PRIVATE_KEY_STR.encode('utf-8')

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin")

SUPABASE_URL = "https://tydqtycjazlxqwmbkymj.supabase.co"
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# ── SUPABASE REST HELPER ────────────────────────────────────────────
def sb_headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

def sb_create_doc(table, data):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    resp = http_requests.post(url, headers=sb_headers(), json=data, timeout=10)
    return resp.status_code in [200, 201]

def sb_get_doc(table, doc_id):
    url = f"{SUPABASE_URL}/rest/v1/{table}?id=eq.{doc_id}&select=*"
    resp = http_requests.get(url, headers=sb_headers(), timeout=10)
    if resp.status_code == 200:
        data = resp.json()
        if len(data) > 0:
            return data[0]
    return None

def sb_delete_doc(table, doc_id):
    url = f"{SUPABASE_URL}/rest/v1/{table}?id=eq.{doc_id}"
    http_requests.delete(url, headers=sb_headers(), timeout=10)

def sb_update_doc(table, doc_id, data):
    url = f"{SUPABASE_URL}/rest/v1/{table}?id=eq.{doc_id}"
    http_requests.patch(url, headers=sb_headers(), json=data, timeout=10)

def sb_query(table, field, op, value):
    # op mapping for Supabase (e.g. eq, gt, lt)
    url = f"{SUPABASE_URL}/rest/v1/{table}?{field}={op}.{value}&select=*"
    resp = http_requests.get(url, headers=sb_headers(), timeout=10)
    if resp.status_code == 200:
        return resp.json()
    return []

# ── FLASK APP ───────────────────────────────────────────────────────
app = Flask(__name__)


@app.route("/api/debug-all", methods=["GET"])
def debug_all():
    pwd = request.args.get("pwd")
    if pwd != ADMIN_PASSWORD:
        return "Unauthorized", 403
    url1 = f"{SUPABASE_URL}/rest/v1/pending_payments?select=*"
    r1 = http_requests.get(url1, headers=sb_headers(), timeout=10)
    p_data = r1.json() if r1.status_code == 200 else r1.text

    url2 = f"{SUPABASE_URL}/rest/v1/activation_codes?select=*"
    r2 = http_requests.get(url2, headers=sb_headers(), timeout=10)
    a_data = r2.json() if r2.status_code == 200 else r2.text

    return jsonify({"pending_payments": p_data, "activation_codes": a_data})

@app.route("/")
def home():
    return "Server is running."

@app.route("/api/latest-version", methods=["GET"])
def get_latest_version():
    version = "1.0.0"
    try:
        # Dynamically fetch the version from the main Github repository so Vercel never needs to be updated manually
        resp = http_requests.get(f"https://raw.githubusercontent.com/kavathiya-ayush/CA-Converter-Releases/main/version.json?t={int(time.time())}", timeout=5)
        if resp.status_code == 200:
            version_data = resp.json()
            version = version_data.get("version", "1.0.0")
    except Exception:
        pass

    return jsonify({
        "version": version,
        "url": f"https://raw.githubusercontent.com/kavathiya-ayush/CA-Converter-Releases/main/ReconX.exe?t={int(time.time())}",
        "release_notes": "Latest Update"
    })

@app.route("/api/notify-payment", methods=["POST"])
def notify_payment():
    data = request.json
    machine_id = data.get("machine_id")
    email = data.get("email")
    days = data.get("days")
    amount = data.get("amount")
    
    if not machine_id or not email:
        return jsonify({"success": False, "error": "Missing parameters"})

    try:
        sb_create_doc("pending_payments", {
            "machine_id": machine_id,
            "email": email,
            "days": int(days),
            "amount": str(amount),
            "status": "pending"
        })
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# ── HTML ────────────────────────────────────────────────────────────
HTML_HEAD = """
    <head>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Admin Dashboard</title>
        <script src="https://cdn.tailwindcss.com"></script>
        <style>
            body { background: #f8fafc; font-family: 'Inter', sans-serif; }
            .glass-panel {
                background: rgba(255, 255, 255, 0.9);
                backdrop-filter: blur(10px);
                border: 1px solid rgba(255, 255, 255, 0.2);
                box-shadow: 0 8px 32px 0 rgba(31, 38, 135, 0.07);
            }
        </style>
    </head>
"""

@app.route("/admin", methods=["GET"])
def admin_dashboard():
    pwd = request.args.get("pwd")
    if pwd != ADMIN_PASSWORD:
        return f"""
        <html>
        {HTML_HEAD}
        <body class="min-h-screen flex items-center justify-center p-4">
            <div class="glass-panel w-full max-w-sm rounded-2xl p-8 text-center">
                <h3 class="text-2xl font-bold text-slate-800 mb-6">Admin Login</h3>
                <form class="flex flex-col gap-4">
                    <input type="password" name="pwd" placeholder="Enter Password" class="w-full text-center px-4 py-3 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none">
                    <button type="submit" class="w-full bg-slate-800 hover:bg-slate-900 text-white font-medium py-3 rounded-lg transition-colors">Login</button>
                </form>
            </div>
        </body>
        </html>
        """

    pending_html = ""
    try:
        docs = sb_query("pending_payments", "status", "eq", "pending")
        for p in docs:
            pending_html += f"""
            <div class="bg-white border border-slate-200 rounded-xl p-5 mb-4 shadow-sm text-left">
                <div class="flex justify-between items-start mb-4">
                    <div>
                        <p class="text-sm text-slate-500 mb-1">Customer Email</p>
                        <p class="font-semibold text-slate-800">{p.get('email')}</p>
                    </div>
                    <div class="text-right">
                        <p class="text-sm text-slate-500 mb-1">Plan</p>
                        <p class="font-bold text-blue-600">₹{p.get('amount')} ({p.get('days')} Days)</p>
                    </div>
                </div>
                <div class="mb-4">
                    <p class="text-xs text-slate-400">Machine ID</p>
                    <p class="font-mono text-sm text-slate-600 bg-slate-50 p-2 rounded mt-1">{p.get('machine_id')}</p>
                </div>
                <div class="flex gap-2 m-0">
                    <form action="/admin/approve" method="POST" class="flex-1 m-0">
                        <input type="hidden" name="pwd" value="{pwd}">
                        <input type="hidden" name="doc_id" value="{p.get('id')}">
                        <input type="hidden" name="machine_id" value="{p.get('machine_id')}">
                        <input type="hidden" name="days" value="{p.get('days')}">
                        <button type="submit" class="w-full bg-green-600 hover:bg-green-700 text-white font-medium py-2 rounded-lg transition-colors flex items-center justify-center gap-1 text-sm">
                            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clip-rule="evenodd" /></svg>
                            Approve
                        </button>
                    </form>
                    <form action="/admin/decline" method="POST" class="flex-1 m-0">
                        <input type="hidden" name="pwd" value="{pwd}">
                        <input type="hidden" name="doc_id" value="{p.get('id')}">
                        <button type="submit" class="w-full bg-red-100 hover:bg-red-200 text-red-700 font-medium py-2 rounded-lg transition-colors flex items-center justify-center gap-1 text-sm border border-red-200">
                            <svg xmlns="http://www.w3.org/2000/svg" class="h-4 w-4" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clip-rule="evenodd" /></svg>
                            Decline
                        </button>
                    </form>
                </div>
            </div>
            """
    except Exception as e:
        pending_html = f'<p class="text-red-500">Error loading data: {e}</p>'
    
    if not pending_html:
        pending_html = """
        <div class="text-center py-12 text-slate-400 bg-white rounded-xl border border-slate-200">
            <svg xmlns="http://www.w3.org/2000/svg" class="h-12 w-12 mx-auto mb-3 opacity-50" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" /></svg>
            <p>No pending payments right now.</p>
        </div>
        """

    active_html = ""
    try:
        approved_docs = sb_query("pending_payments", "status", "eq", "approved")
        if approved_docs:
            for p in approved_docs:
                active_html += f"""
                <div class="bg-slate-50 border border-slate-200 rounded-lg p-4 mb-3 shadow-sm text-left">
                    <div class="flex justify-between items-center">
                        <div>
                            <p class="font-semibold text-slate-800 text-sm">{p.get('email', 'Manual Generation')}</p>
                            <p class="text-xs text-slate-500 font-mono mt-1">ID: {p.get('machine_id')}</p>
                        </div>
                        <div class="text-right flex flex-col items-end">
                            <span class="bg-green-100 text-green-800 text-xs font-medium px-2.5 py-0.5 rounded-full border border-green-200 mb-1">Approved</span>
                            <p class="text-xs text-slate-500 mb-2">{p.get('days')} Days</p>
                            <form action="/admin/revoke_license" method="POST" class="m-0">
                                <input type="hidden" name="pwd" value="{pwd}">
                                <input type="hidden" name="doc_id" value="{p.get('id')}">
                                <button type="submit" class="text-[10px] uppercase font-bold bg-white text-red-500 hover:bg-red-50 px-2 py-1 rounded border border-red-200 transition-colors" title="Removes from active dashboard (Note: Does not kill offline apps)">
                                    Revoke
                                </button>
                            </form>
                        </div>
                    </div>
                </div>
                """
        else:
            active_html = '<p class="text-sm text-slate-500 italic text-center py-4">No active licenses found.</p>'
    except Exception as e:
        active_html = f'<p class="text-red-500 text-sm">Error loading active licenses: {e}</p>'

    return f"""
    <html>
    {HTML_HEAD}
    <body class="min-h-screen p-4 md:p-8 flex justify-center">
        <div class="glass-panel w-full max-w-lg rounded-2xl p-6 md:p-8 h-fit">
            <div class="flex items-center justify-between mb-8 border-b border-slate-200 pb-4">
                <div>
                    <h2 class="text-2xl font-bold text-slate-800">Admin Dashboard</h2>
                    <p class="text-sm text-slate-500">Review and approve offline licenses.</p>
                </div>
                <div class="bg-blue-100 text-blue-800 p-2 rounded-lg">
                    <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
                </div>
            </div>
            
            <div class="flex flex-col mb-8">
                {pending_html}
            </div>
            
            <div class="border-t border-slate-200 pt-8 mb-8">
                <h3 class="text-lg font-bold text-slate-800 mb-4 flex items-center justify-between">
                    Active Licenses
                    <span class="bg-blue-100 text-blue-800 text-xs font-semibold px-2 py-1 rounded-full">Approved</span>
                </h3>
                <div class="flex flex-col max-h-60 overflow-y-auto pr-2 custom-scrollbar">
                    {active_html}
                </div>
            </div>
            
            <div class="pt-8 border-t border-slate-200">
                <h3 class="text-lg font-bold text-slate-800 mb-4">Manual Code Generation</h3>
                <form action="/admin/manual_generate" method="POST" class="bg-slate-50 p-5 rounded-xl border border-slate-200 shadow-inner flex flex-col gap-4">
                    <input type="hidden" name="pwd" value="{pwd}">
                    
                    <div>
                        <label class="block text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Machine ID</label>
                        <input type="text" name="machine_id" required placeholder="Paste Machine ID here" class="w-full font-mono text-sm px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none">
                    </div>
                    
                    <div>
                        <label class="block text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Plan Duration</label>
                        <select name="days" class="w-full text-sm px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none bg-white">
                            <option value="30">1 Month (30 Days)</option>
                            <option value="60">2 Months (60 Days)</option>
                            <option value="90">3 Months (90 Days)</option>
                        </select>
                    </div>
                    
                    <button type="submit" class="w-full mt-2 bg-slate-800 hover:bg-slate-900 text-white font-medium py-2 rounded-lg transition-colors flex items-center justify-center gap-2">
                        <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5 text-yellow-400" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>
                        Generate Code Instantly
                    </button>
                </form>
            </div>
        </div>
    </body>
    </html>
    """

@app.route("/admin/approve", methods=["POST"])
def admin_approve():
    pwd = request.form.get("pwd")
    if pwd != ADMIN_PASSWORD:
        return "Unauthorized", 403

    doc_id = request.form.get("doc_id")
    machine_id = request.form.get("machine_id")
    days = int(request.form.get("days", 30))

    # Generate Short Code
    raw_uuid = str(uuid.uuid4()).upper().replace("-", "")
    short_code = f"{raw_uuid[:4]}-{raw_uuid[4:8]}"

    try:
        # Save activation code
        sb_create_doc("activation_codes", {
            "id": short_code,
            "machine_id": machine_id,
            "days": days
        })

        # Mark pending payment as approved
        sb_update_doc("pending_payments", doc_id, {
            "status": "approved",
            "short_code": short_code
        })
    except Exception as e:
        return f"Error: {e}", 500

    return f"""
    <html>
    {HTML_HEAD}
    <body class="min-h-screen p-4 flex items-center justify-center">
        <div class="glass-panel w-full max-w-md rounded-2xl p-8 text-center">
            <div class="mx-auto w-16 h-16 bg-green-100 rounded-full flex items-center justify-center mb-4">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-8 w-8 text-green-600" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" /></svg>
            </div>
            <h2 class="text-2xl font-bold text-slate-800 mb-2">Approved Successfully!</h2>
            <p class="text-sm text-slate-500 mb-6">Send this code to the user via WhatsApp or Email.</p>
            
            <div class="bg-slate-50 border-2 border-dashed border-slate-300 rounded-xl p-4 md:p-6 mb-8 w-full overflow-hidden">
                <div class="font-mono text-2xl md:text-4xl font-bold text-blue-600 tracking-widest break-all whitespace-nowrap">{short_code}</div>
            </div>
            
            <a href="/admin?pwd={pwd}" class="inline-flex items-center gap-2 text-slate-600 hover:text-slate-900 transition-colors font-medium">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clip-rule="evenodd" /></svg>
                Back to Dashboard
            </a>
        </div>
    </body>
    </html>
    """

@app.route("/admin/revoke_license", methods=["POST"])
def admin_revoke_license():
    pwd = request.form.get("pwd")
    if pwd != ADMIN_PASSWORD:
        return "Unauthorized", 403

    doc_id = request.form.get("doc_id")
    if not doc_id:
        return "doc_id is required", 400

    try:
        # Mark pending payment as revoked
        sb_update_doc("pending_payments", doc_id, {
            "status": "revoked"
        })
    except Exception as e:
        return f"Error: {e}", 500

    # Redirect back to dashboard
    return f"""
    <html>
    <head><meta http-equiv="refresh" content="0; url=/admin?pwd={pwd}" /></head>
    <body>Revoking...</body>
    </html>
    """

@app.route("/admin/decline", methods=["POST"])
def admin_decline():
    pwd = request.form.get("pwd")
    if pwd != ADMIN_PASSWORD:
        return "Unauthorized", 403

    doc_id = request.form.get("doc_id")

    try:
        # Mark pending payment as declined
        sb_update_doc("pending_payments", doc_id, {
            "status": "declined"
        })
    except Exception as e:
        return f"Error: {e}", 500

    # Redirect back to dashboard
    return f"""
    <html>
    <head><meta http-equiv="refresh" content="0; url=/admin?pwd={pwd}" /></head>
    <body>Declining...</body>
    </html>
    """

@app.route("/admin/manual_generate", methods=["POST"])
def admin_manual_generate():
    pwd = request.form.get("pwd")
    if pwd != ADMIN_PASSWORD:
        return "Unauthorized", 403

    machine_id = request.form.get("machine_id", "").strip()
    days = int(request.form.get("days", 30))

    if not machine_id:
        return "Machine ID is required", 400

    # Generate Short Code
    raw_uuid = str(uuid.uuid4()).upper().replace("-", "")
    short_code = f"{raw_uuid[:4]}-{raw_uuid[4:8]}"

    try:
        # Save activation code directly
        sb_create_doc("activation_codes", {
            "id": short_code,
            "machine_id": machine_id,
            "days": days
        })

        # Also add a dummy pending_payment marked as 'approved' so it appears in the Active Licenses list
        sb_create_doc("pending_payments", {
            "machine_id": machine_id,
            "days": days,
            "amount": 0,
            "email": "Manual Generation",
            "status": "approved",
            "short_code": short_code
        })
    except Exception as e:
        return f"Error: {e}", 500

    return f"""
    <html>
    {HTML_HEAD}
    <body class="min-h-screen p-4 flex items-center justify-center">
        <div class="glass-panel w-full max-w-md rounded-2xl p-8 text-center">
            <div class="mx-auto w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center mb-4">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-8 w-8 text-blue-600" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>
            </div>
            <h2 class="text-2xl font-bold text-slate-800 mb-2">Code Generated!</h2>
            <p class="text-sm text-slate-500 mb-6">Send this code to the user for Machine ID: <br><span class="font-mono text-xs">{machine_id}</span></p>
            
            <div class="bg-slate-50 border-2 border-dashed border-slate-300 rounded-xl p-4 md:p-6 mb-8 w-full overflow-hidden">
                <div class="font-mono text-2xl md:text-4xl font-bold text-blue-600 tracking-widest break-all whitespace-nowrap">{short_code}</div>
            </div>
            
            <a href="/admin?pwd={pwd}" class="inline-flex items-center gap-2 text-slate-600 hover:text-slate-900 transition-colors font-medium">
                <svg xmlns="http://www.w3.org/2000/svg" class="h-5 w-5" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clip-rule="evenodd" /></svg>
                Back to Dashboard
            </a>
        </div>
    </body>
    </html>
    """

@app.route("/api/check-revoked", methods=["POST"])
def check_revoked():
    data = request.json
    short_code = data.get("short_code")
    if not short_code:
        return jsonify({"revoked": False})
    
    docs = sb_query("pending_payments", "short_code", "eq", short_code)
    if docs and len(docs) > 0:
        if docs[0].get("status") == "revoked":
            return jsonify({"revoked": True})
            
    return jsonify({"revoked": False})

@app.route("/api/exchange", methods=["POST"])
def exchange():
    data = request.json
    machine_id = data.get("machine_id")
    short_code = data.get("short_code")
    
    try:
        record = sb_get_doc("activation_codes", short_code)
    except Exception as e:
        return jsonify({"error": f"Server error: {e}"}), 500
        
    if not record:
        return jsonify({"error": "Invalid or expired code."}), 400
        
    if record["machine_id"] != machine_id:
        return jsonify({"error": "This code was purchased for a different machine."}), 403
        
    days = record["days"]
    
    old_payload = data.get("old_payload")
    old_signature = data.get("old_signature")
    
    base_time = int(time.time())
    private_key = serialization.load_pem_private_key(PRIVATE_KEY_PEM, password=None)
    public_key = private_key.public_key()
    
    if old_payload and old_signature:
        try:
            sig_bytes = base64.b64decode(old_signature)
            public_key.verify(sig_bytes, old_payload.encode('utf-8'))
            
            old_data = json.loads(old_payload)
            if old_data.get("machine_id") == machine_id:
                old_expiry = old_data.get("expiry_timestamp", 0)
                if old_expiry > base_time:
                    base_time = old_expiry
        except Exception:
            pass # Invalid signature or format, ignore and use current time
            
    expiry = base_time + (days * 24 * 60 * 60)
    
    payload = {
        "machine_id": machine_id,
        "expiry_timestamp": expiry,
        "issued_at": int(time.time()),
        "days_granted": days,
        "short_code": short_code,
        "plan": f"{days} Days"
    }
    
    payload_str = json.dumps(payload)
    
    private_key = serialization.load_pem_private_key(PRIVATE_KEY_PEM, password=None)
    signature = private_key.sign(payload_str.encode('utf-8'))
    signature_b64 = base64.b64encode(signature).decode('utf-8')
    
    # Delete so code can't be reused
    try:
        sb_delete_doc("activation_codes", short_code)
    except:
        pass
    
    return jsonify({
        "payload": payload_str,
        "signature": signature_b64
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
