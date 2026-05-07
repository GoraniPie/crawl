import base64
import json
import urllib.parse
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
import logging
import sqlite3

# This needs to run in the webtiles context where config is available, 
# but for now we can just hardcode or read from a known path for the test
# Actually, it's better to read from Laravel's .env file directly so it's always in sync.

def get_laravel_app_key(env_path):
    import os
    if 'APP_KEY' in os.environ:
        val = os.environ['APP_KEY']
        if val.startswith('base64:'):
            return val[7:]
        if val:
            return val

    try:
        with open(env_path, 'r') as f:
            for line in f:
                if line.startswith('APP_KEY='):
                    val = line.strip().split('=', 1)[1]
                    if val.startswith('base64:'):
                        return val[7:]
                    return val
    except Exception as e:
        logging.error("Could not read Laravel APP_KEY: %s", e)
    return None

def decrypt_laravel_session_cookie(cookie_string, app_key_base64):
    if not cookie_string or not app_key_base64:
        return None
        
    try:
        app_key = base64.b64decode(app_key_base64)
        decoded_cookie = urllib.parse.unquote(cookie_string)
        
        try:
            payload_json_bytes = base64.b64decode(decoded_cookie)
            payload_json = payload_json_bytes.decode('utf-8')
        except Exception:
            # Not a valid base64 JSON string (e.g. old or non-Laravel cookie)
            return None
            
        payload = json.loads(payload_json)
        
        iv = base64.b64decode(payload['iv'])
        value = base64.b64decode(payload['value'])
        
        cipher = Cipher(algorithms.AES(app_key), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()
        decrypted_padded = decryptor.update(value) + decryptor.finalize()
        
        padding_length = decrypted_padded[-1]
        decrypted = decrypted_padded[:-padding_length]
        
        # Format: "hash|session_id"
        decrypted_str = decrypted.decode('utf-8')
        if '|' in decrypted_str:
            return decrypted_str.split('|')[1]
        return decrypted_str
    except Exception as e:
        logging.error("Failed to decrypt Laravel cookie: %s", e)
        return None

def get_user_from_laravel_session(session_id, db_path):
    if not session_id:
        return None
        
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        # Find the user_id for this session
        cursor.execute("SELECT user_id FROM sessions WHERE id = ?", (session_id,))
        row = cursor.fetchone()
        if not row or row[0] is None:
            return None
            
        user_id = row[0]
        # Find the username for this user_id
        cursor.execute("SELECT username FROM dglusers WHERE id = ?", (user_id,))
        user_row = cursor.fetchone()
        if user_row:
            return user_row[0]
            
    except Exception as e:
        logging.error("Failed to query Laravel session DB: %s", e)
    finally:
        if 'conn' in locals():
            conn.close()
            
    return None
