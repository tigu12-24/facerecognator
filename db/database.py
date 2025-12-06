# db/database.py
# This module handles all interactions with the SQLite database,
# including admin management, student data, access logs, and settings.
# It is refactored to accept the database file path externally.

import sqlite3
import bcrypt # For password hashing
import os
import sys
from datetime import datetime, timedelta, time as dt_time # Import datetime, timedelta, and time
import json # For storing settings as JSON
import shutil # For deleting student directories (newly used here)

# --- Configuration and Paths ---
# Removed base_path calculation from here.
# The database file path will be passed to the functions that need it.


# --- Password Hashing Functions ---

def hash_password(password):
    """Hashes a password using bcrypt."""
    # Ensure password is bytes
    if not isinstance(password, bytes):
        password_bytes = password.encode('utf-8')
    else:
        password_bytes = password
    # Generate a salt and hash the password
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)
    # Return both the hashed password and the salt (as bytes)
    return hashed, salt

def check_password(stored_password_hash, provided_password):
    """Checks a provided password against a stored bcrypt hash."""
    # Ensure inputs are bytes
    if not isinstance(stored_password_hash, bytes):
        # Attempt to decode if it's a string, assuming it was stored as text
        try:
            stored_password_hash_bytes = stored_password_hash.encode('utf-8')
        except Exception:
            return False # Cannot proceed if stored hash is not bytes or convertible string
    else:
        stored_password_hash_bytes = stored_password_hash

    if not isinstance(provided_password, bytes):
        provided_password_bytes = provided_password.encode('utf-8')
    else:
        provided_password_bytes = provided_password

    try:
        result = bcrypt.checkpw(provided_password_bytes, stored_password_hash_bytes)
        return result
    except Exception:
        return False


# --- Database Connection ---

def get_db_connection(db_path):
    """Establishes and returns a connection to the SQLite database."""
    try:
        # Ensure the directory for the database file exists
        db_dir = os.path.dirname(db_path)
        os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row # Allows accessing columns by name
        return conn
    except sqlite3.Error as e:
        print(f"[DEBUG - db] Database connection error: {e}")
        return None

# --- Database Initialization ---

def initialize_database(db_path):
    """Initializes the database schema if tables do not exist."""
    print(f"[DEBUG - db] Initializing database at: {db_path}") # Debug print
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()

            # Admins table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS admins (
                    admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash BLOB NOT NULL, -- Store hash as BLOB
                    role TEXT NOT NULL DEFAULT 'admin' -- e.g., 'super_admin', 'admin'
                )
            ''')
            print("[DEBUG - db] Admins table checked/created.") # Debug print

            # Students table (Added face_image_dir column to store relative path to images)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS students (
                    student_id TEXT PRIMARY KEY UNIQUE,
                    name TEXT NOT NULL,
                    department TEXT,
                    face_image_dir TEXT -- Relative path to the directory containing face images (relative to KNOWN_FACES_DIR)
                )
            ''')
            print("[DEBUG - db] Students table checked/created. (face_image_dir column added/exists).") # Debug print

            # Access Log table (Added meal_type column for granular logging)
            # IMPORTANT: if upgrading existing DB, ALTER TABLE ADD COLUMN meal_type
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS access_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT, -- Can be NULL for unknown faces
                    student_name TEXT, -- Can be 'Unknown'
                    timestamp TEXT NOT NULL, -- Store timestamp as TEXT (ISO8601 format)
                    result TEXT NOT NULL, -- e.g., 'Access Granted', 'Access Denied', 'Manual Override Granted', 'Manual Override Denied'
                    meal_type TEXT, -- NEW: e.g., 'Breakfast', 'Lunch', 'Dinner', or NULL for non-meal logs
                    reason TEXT, -- Reason for denial or override details
                    performed_by_admin TEXT, -- Username of admin for manual overrides
                    FOREIGN KEY (student_id) REFERENCES students (student_id) ON DELETE SET NULL -- Link to students table
                )
            ''')
            print("[DEBUG - db] Access log table checked/created (meal_type column added/exists).") # Debug print

            # Settings table (for meal times)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS settings (
                    setting_name TEXT PRIMARY KEY,
                    setting_value TEXT
                )
            ''')
            print("[DEBUG - db] Settings table checked/created.") # Debug print

            conn.commit()
            print("[DEBUG - db] Database schema initialized successfully.") # Debug print
            return True
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Error initializing database: {e}")
            return False
        finally:
            if conn: conn.close()
            print("[DEBUG - db] Database connection closed after initialization.") # Debug print
    return False


# --- Admin Management Functions ---

def admin_exists(db_path):
    """Checks if any admin accounts exist in the database."""
    print(f"[DEBUG - db] Checking if admin exists in DB: {db_path}") # Debug print
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM admins")
            count = cursor.fetchone()[0]
            print(f"[DEBUG - db] Admin count: {count}") # Debug print
            return count > 0
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error checking admin existence: {e}")
            return False # Assume no admins exist if there's a DB error
        finally:
            if conn: conn.close()
    return False # Return False if cannot connect to DB

def add_admin(db_path, username, password, role='admin'):
    """Adds a new admin account to the database."""
    print(f"[DEBUG - db] Adding admin '{username}' with role '{role}' to DB: {db_path}.")
    hashed_password, _ = hash_password(password) # Salt is part of bcrypt hash
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("INSERT INTO admins (username, password_hash, role) VALUES (?, ?, ?)",
                           (username, hashed_password, role))
            conn.commit()
            print(f"[DEBUG - db] Admin '{username}' added successfully.")
            return True
        except sqlite3.IntegrityError:
            print(f"[DEBUG - db] Admin '{username}' already exists.")
            return False # Indicate that the username is already taken
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error adding admin: {e}")
            return False
        finally:
            if conn: conn.close()
    return False


def find_admin_by_username(db_path, username):
    """Finds an admin by username in the database and returns their data."""
    print(f"[DEBUG - db] Finding admin '{username}' in DB: {db_path}.")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT admin_id, username, password_hash, role FROM admins WHERE username = ?", (username,))
            admin_data = cursor.fetchone()
            if admin_data:
                print(f"[DEBUG - db] Admin '{username}' found.")
                return dict(admin_data) # Convert Row object to dictionary
            else:
                print(f"[DEBUG - db] Admin '{username}' not found.")
                return None
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error finding admin: {e}")
            return None
        finally:
            if conn: conn.close()
    return None

def update_admin_credentials(db_path, old_username, new_username, new_password):
    """Updates the username and/or password for an admin."""
    print(f"[DEBUG - db] Attempting to update credentials for admin '{old_username}' to new username '{new_username}' in DB: {db_path}.")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            # First, check if the new_username already exists and is different from the old_username
            if new_username and new_username != old_username: # Only check if new_username is provided and is actually different
                cursor.execute("SELECT COUNT(*) FROM admins WHERE username = ?", (new_username,))
                if cursor.fetchone()[0] > 0:
                    print(f"[DEBUG - db] New username '{new_username}' already taken.")
                    return False # New username already exists

            # Hash the new password if provided
            hashed_password = None
            if new_password:
                hashed_password, _ = hash_password(new_password)
                print("[DEBUG - db] New password hashed.")

            # Build the UPDATE query dynamically based on what's being updated
            update_fields = []
            params = []
            if new_username and new_username != old_username:
                update_fields.append("username = ?")
                params.append(new_username)
            if hashed_password:
                update_fields.append("password_hash = ?")
                params.append(hashed_password)

            if not update_fields:
                print("[DEBUG - db] No changes requested for admin credentials.")
                return False # No changes to apply

            query = f"UPDATE admins SET {', '.join(update_fields)} WHERE username = ?"
            params.append(old_username) # The old username is used to target the correct record

            cursor.execute(query, tuple(params))
            conn.commit()
            if cursor.rowcount > 0:
                print(f"[DEBUG - db] Admin '{old_username}' credentials updated successfully.")
                return True
            else:
                print(f"[DEBUG - db] Admin '{old_username}' not found, no update performed.")
                return False
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error updating admin credentials: {e}")
            return False
        finally:
            if conn: conn.close()
    return False

# --- Student Management Functions ---

def save_student_to_db(db_path, student_id, name, department, known_faces_dir):
    """
    Saves a new student or updates an existing one in the database.
    Also ensures the face_image_dir is correctly set/updated.
    """
    print(f"[DEBUG - db] Saving student ID: {student_id}, Name: {name}, Dept: {department}, DB: {db_path}, Known Faces Dir: {known_faces_dir}.")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            face_image_dir = student_id # This is the relative path/directory name

            cursor.execute("SELECT COUNT(*) FROM students WHERE student_id = ?", (student_id,))
            exists = cursor.fetchone()[0] > 0

            if exists:
                cursor.execute("UPDATE students SET name = ?, department = ?, face_image_dir = ? WHERE student_id = ?",
                               (name, department, face_image_dir, student_id))
                print(f"[DEBUG - db] Updated student {student_id}.")
            else:
                cursor.execute("INSERT INTO students (student_id, name, department, face_image_dir) VALUES (?, ?, ?, ?)",
                               (student_id, name, department, face_image_dir))
                print(f"[DEBUG - db] Inserted new student {student_id}.")

            conn.commit()
            return True
        except sqlite3.IntegrityError as e:
            print(f"[DEBUG - db] Database Integrity Error saving student (e.g., duplicate ID): {e}")
            return False
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error saving student: {e}")
            return False
        finally:
            if conn: conn.close()
    return False


def load_students_from_db(db_path, query=None):
    """
    Loads all students from the database.
    If a query is provided, filters students by name or ID.
    Returns a dictionary of student data keyed by student_id.
    """
    print(f"[DEBUG - db] Loading students from DB: {db_path} with query: '{query}'.")
    conn = get_db_connection(db_path)
    students_data = {}
    if conn:
        try:
            cursor = conn.cursor()
            if query:
                cursor.execute("SELECT student_id, name, department, face_image_dir FROM students WHERE student_id LIKE ? OR name LIKE ? OR department LIKE ?",
                               ('%' + query + '%', '%' + query + '%', '%' + query + '%')) # Added department to search
                print(f"[DEBUG - db] Executed filtered query for '{query}'.")
            else:
                cursor.execute("SELECT student_id, name, department, face_image_dir FROM students")
                print("[DEBUG - db] Executed query for all students.")

            rows = cursor.fetchall()
            for row in rows:
                student_id = row['student_id']
                students_data[student_id] = {
                    'name': row['name'],
                    'department': row['department'],
                    'face_image_dir': row['face_image_dir']
                }
            print(f"[DEBUG - db] Loaded {len(students_data)} students.")
            return students_data
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error loading students: {e}")
            return {}
        finally:
            if conn: conn.close()
    return {}

def get_student_name_from_db(db_path, student_id):
    """Retrieves the student's name from the database given their ID."""
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM students WHERE student_id = ?", (student_id,))
            result = cursor.fetchone()
            if result:
                return result['name']
            else:
                return student_id # Return ID if name not found
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error getting student name: {e}")
            return student_id
        finally:
            if conn: conn.close()
    return student_id # Return ID if no DB connection

def delete_student_from_db(db_path, student_id, known_faces_dir):
    """
    Deletes a student record from the database and their associated face image directory.
    Includes explicit error handling for file system operations.
    """
    print(f"[DEBUG - db] Deleting student ID: {student_id} from DB: {db_path}.")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()

            # First, get the face_image_dir from the database BEFORE deleting the student record
            cursor.execute("SELECT face_image_dir FROM students WHERE student_id = ?", (student_id,))
            result = cursor.fetchone()
            face_image_dir_relative = result['face_image_dir'] if result else None

            # Delete the student from the database
            cursor.execute("DELETE FROM students WHERE student_id = ?", (student_id,))
            conn.commit()

            if cursor.rowcount > 0:
                print(f"[DEBUG - db] Student {student_id} deleted from database.")

                # Now, attempt to delete the associated face image directory
                if face_image_dir_relative:
                    student_face_dir_absolute = os.path.join(known_faces_dir, face_image_dir_relative)
                    if os.path.exists(student_face_dir_absolute):
                        try:
                            shutil.rmtree(student_face_dir_absolute)
                            print(f"[DEBUG - db] Successfully deleted face directory: {student_face_dir_absolute}.")
                        except OSError as e:
                            print(f"[DEBUG - db] Error deleting student face directory {student_face_dir_absolute}: {e}.")
                            return True # Student removed from DB, so return True even if directory deletion fails
                    else:
                        print(f"[DEBUG - db] Face directory not found for student {student_id} at {student_face_dir_absolute}. (Already deleted or never existed).")
                else:
                    print(f"[DEBUG - db] No face_image_dir found for student {student_id} in DB.")

                # Delete associated access log entries for this student
                cursor.execute("DELETE FROM access_log WHERE student_id = ?", (student_id,))
                conn.commit()
                print(f"[DEBUG - db] Deleted access log entries for student {student_id}.")

                return True
            else:
                print(f"[DEBUG - db] Student {student_id} not found in database for deletion.")
                return False
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error deleting student: {e}")
            return False
        finally:
            if conn: conn.close()
    return False


# --- Meal Access Log Functions ---

def log_access_db(db_path, student_id, student_name, result, meal_type=None, reason=None, performed_by_admin=None, timestamp=None):
    """
    A generic function to log any type of access result to the database,
    including manual overrides.
    """
    if timestamp is None:
        timestamp = datetime.now().isoformat() # Use ISO format
    print(f"[DEBUG - db] Logging generic access: ID={student_id}, Name={student_name}, Result='{result}', MealType='{meal_type}', Reason='{reason}', Admin='{performed_by_admin}' at {timestamp}.")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO access_log (student_id, student_name, timestamp, result, meal_type, reason, performed_by_admin) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (student_id, student_name, timestamp, result, meal_type, reason, performed_by_admin)
            )
            conn.commit()
            print(f"[DEBUG - db] Generic access logged successfully for student_id: {student_id}.")
            return True
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error logging generic access: {e}")
            return False
        finally:
            if conn: conn.close()
    return False

def log_meal_access(db_path, student_id, student_name, meal_type, performed_by_admin=None):
    """Logs a successful meal access for a student."""
    return log_access_db(db_path, student_id, student_name, "Access Granted", meal_type, performed_by_admin=performed_by_admin)

def log_access_denied(db_path, student_id, student_name, meal_type, reason, performed_by_admin=None): # ADDED performed_by_admin
    """Logs a denied meal access attempt."""
    return log_access_db(db_path, student_id, student_name, "Access Denied", meal_type, reason=reason, performed_by_admin=performed_by_admin) # PASSED performed_by_admin

def get_last_access_time(db_path, student_id, meal_type=None, result_type='Access Granted'):
    """
    Retrieves the last access time for a given student, optionally filtered by meal type and result type.
    Returns a datetime object or None.
    """
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            query = """
                SELECT MAX(timestamp) FROM access_log
                WHERE student_id = ? AND result = ?
            """
            params = [student_id, result_type]

            if meal_type:
                query += " AND meal_type = ?"
                params.append(meal_type)

            cursor.execute(query, tuple(params))
            result_timestamp_str = cursor.fetchone()[0]

            if result_timestamp_str:
                return datetime.fromisoformat(result_timestamp_str)
            return None
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error getting last access time: {e}")
            return None
        finally:
            if conn: conn.close()
    return None

def load_access_log_from_db(db_path, query=None):
    """
    Loads access log entries from the database, newest first,
    filtering for 'Access Granted' status.
    If a query is provided, further filters logs by student name or ID.
    Returns a list of dictionaries.
    """
    print(f"[DEBUG - db] load_access_log_from_db: Called with query: '{query}' using DB: {db_path}.")
    conn = get_db_connection(db_path)
    logs = []
    if conn:
        try:
            cursor = conn.cursor()
            sql = """
                SELECT student_id, student_name, timestamp, result, meal_type, reason, performed_by_admin
                FROM access_log
                WHERE result = 'Access Granted'
            """
            params = ()

            if query:
                sql += " AND (student_id LIKE ? OR student_name LIKE ?)"
                params = (f"%{query}%", f"%{query}%")

            sql += " ORDER BY timestamp DESC"

            print(f"[DEBUG - db] load_access_log_from_db: Executing SQL: {sql} with params: {params}.")

            cursor.execute(sql, params)
            rows = cursor.fetchall()
            print(f"[DEBUG - db] load_access_log_from_db: Fetched {len(rows) if rows else 0} rows.")

            for row in rows:
                log_entry = dict(row) # Convert Row object to dictionary
                logs.append(log_entry)
            print(f"[DEBUG - db] Loaded {len(logs)} 'Access Granted' log entries.")
            return logs
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error loading access log: {e}")
            return []
        finally:
            if conn: conn.close()
    return []


def get_daily_granted_meal_counts(db_path):
    """
    Calculates the total number of 'Access Granted' meals for the current day
    and a breakdown by meal type (Breakfast, Lunch, Dinner).
    Returns a dictionary: {'total': count, 'Breakfast': count, 'Lunch': count, 'Dinner': count}.
    """
    print(f"[DEBUG - db] get_daily_granted_meal_counts: Called for DB: {db_path}.")
    conn = get_db_connection(db_path)
    counts = {'total': 0, 'Breakfast': 0, 'Lunch': 0, 'Dinner': 0}
    if conn:
        try:
            cursor = conn.cursor()
            today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            today_end = datetime.now().replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()

            print(f"[DEBUG - db] get_daily_granted_meal_counts: Checking logs from {today_start} to {today_end}.")

            cursor.execute("""
                SELECT COUNT(*) FROM access_log
                WHERE result = 'Access Granted'
                AND timestamp BETWEEN ? AND ?
            """, (today_start, today_end))
            counts['total'] = cursor.fetchone()[0]
            print(f"[DEBUG - db] Total granted today: {counts['total']}.")

            cursor.execute("""
                SELECT meal_type, COUNT(*) FROM access_log
                WHERE result = 'Access Granted'
                AND timestamp BETWEEN ? AND ?
                AND meal_type IS NOT NULL
                GROUP BY meal_type
            """, (today_start, today_end))
            meal_rows = cursor.fetchall()

            for row in meal_rows:
                meal_type = row['meal_type']
                count = row['COUNT(*)']
                if meal_type in counts:
                    counts[meal_type] = count
                print(f"[DEBUG - db] Granted for {meal_type}: {count}.")

        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error getting daily granted meal counts: {e}.")
        finally:
            if conn: conn.close()
    return counts


def refresh_daily_meal_access(db_path):
    """
    Deletes all 'Access Granted' and 'Manual Override Granted' log entries
    for the previous day or earlier, ensuring daily meal limits reset.
    This is intended to clear daily meal logs at the start of a new day.
    """
    print(f"[DEBUG - db] Initiating daily meal access refresh for DB: {db_path}...")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            cutoff_timestamp_iso = today_start.isoformat()

            print(f"[DEBUG - db] refresh_daily_meal_access: Deleting 'Access Granted' logs before {cutoff_timestamp_iso}.")

            cursor.execute("""
                DELETE FROM access_log
                WHERE (result = 'Access Granted' OR result = 'Manual Override Granted')
                AND timestamp < ?
            """, (cutoff_timestamp_iso,))

            deleted_count = cursor.rowcount
            conn.commit()
            print(f"[DEBUG - db] Refreshed daily meal access logs. Deleted {deleted_count} entries before {cutoff_timestamp_iso}.")
            return deleted_count
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error during daily meal access refresh: {e}.")
            return 0
        finally:
            if conn: conn.close()
    return 0

# --- Settings Management Functions ---

def save_setting(db_path, setting_name, setting_value):
    """Saves a setting to the database."""
    print(f"[DEBUG - db] Saving setting '{setting_name}': '{setting_value}' to DB: {db_path}.")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("INSERT OR REPLACE INTO settings (setting_name, setting_value) VALUES (?, ?)",
                           (setting_name, setting_value))
            conn.commit()
            print(f"[DEBUG - db] Setting '{setting_name}' saved successfully.")
            return True
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error saving setting '{setting_name}': {e}.")
            return False
        finally:
            if conn: conn.close()
    return False

def load_settings(db_path):
    """Loads all settings from the database."""
    print(f"[DEBUG - db] Loading all settings from DB: {db_path}.")
    conn = get_db_connection(db_path)
    settings = {}
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT setting_name, setting_value FROM settings")
            rows = cursor.fetchall()
            for row in rows:
                settings[row['setting_name']] = row['setting_value']
            print(f"[DEBUG - db] Loaded {len(settings)} settings.")
            return settings
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error loading settings: {e}.")
            return {}
        finally:
            if conn: conn.close()
    return {}

# --- Meal Logic Helper Functions ---

def parse_time_range(time_str):
    """Parses a 'HH:MM-HH:MM' time range string into start and end time objects."""
    if not time_str or '-' not in time_str:
        return dt_time(0, 0), dt_time(0, 0) # Default to 00:00-00:00 if invalid

    try:
        start_str, end_str = time_str.split('-')
        start_time = dt_time.fromisoformat(start_str.strip())
        end_time = dt_time.fromisoformat(end_str.strip())
        return start_time, end_time
    except ValueError as e:
        print(f"[DEBUG - db] Error parsing time range string '{time_str}': {e}.")
        return dt_time(0, 0), dt_time(0, 0)


def get_current_meal_period(db_path):
    """Determines the current meal period based on settings loaded from the database and current time."""
    print(f"[DEBUG - db] get_current_meal_period: Called using DB: {db_path}.")
    now_time = datetime.now().time()
    settings = load_settings(db_path)

    meal_periods = {
        "Breakfast": settings.get("breakfast", "07:00-09:00"),
        "Lunch": settings.get("lunch", "12:00-14:00"),
        "Dinner": settings.get("dinner", "18:00-20:00")
    }

    current_period = None

    for period_name, time_range_str in meal_periods.items():
        start_time, end_time = parse_time_range(time_range_str)

        if end_time < start_time: # Overnight period
            if now_time >= start_time or now_time <= end_time:
                 current_period = period_name
                 break
        else: # Same-day period
            if start_time <= now_time <= end_time:
                current_period = period_name
                break

    print(f"[DEBUG - db] get_current_meal_period: Determined current period: {current_period}.")
    return current_period # Returns "Breakfast", "Lunch", "Dinner", or None


def check_meal_limit(db_path, student_id):
    """
    Checks if a student is allowed to have a meal based on the daily limit
    and the current meal period.
    Returns a tuple: (is_allowed: bool, meal_type: str or denial_reason: str).
    If granted, returns (True, meal_type).
    If denied, returns (False, denial_reason).
    """
    print(f"[DEBUG - db] check_meal_limit: Called for student ID: {student_id} using DB: {db_path}.")
    if not student_id or student_id == "Unknown":
        print("[DEBUG - db] check_meal_limit: Invalid or Unknown student ID, denying access.")
        return False, "Access Denied - Unknown Student"

    settings = load_settings(db_path)
    daily_limit_str = settings.get("limit", "1") # Default to 1 for robust access control
    try:
        daily_limit = int(daily_limit_str)
        if daily_limit < 0:
            daily_limit = float('inf') # Unlimited if negative
            print(f"[DEBUG - db] check_meal_limit: Daily limit is negative ({daily_limit_str}), setting to unlimited.")
        else:
            print(f"[DEBUG - db] check_meal_limit: Daily limit is {daily_limit}.")
    except ValueError:
        daily_limit = 1 # Fallback to 1 if setting is invalid
        print(f"[DEBUG - db] check_meal_limit: Invalid daily limit setting '{daily_limit_str}', defaulting to {daily_limit}.")


    current_meal_period = get_current_meal_period(db_path)

    if current_meal_period is None:
        print("[DEBUG - db] check_meal_limit: No current meal period, denying access.")
        return False, "Access Denied - Not Meal Time"

    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            today_date = datetime.now().date()

            # For checking if a meal in *this specific period* has been granted today
            # We need to consider overnight periods here for the query range
            current_period_range_str = settings.get(current_meal_period.lower(), "00:00-23:59") # e.g. "breakfast"
            period_start_time_obj, period_end_time_obj = parse_time_range(current_period_range_str)

            # Determine actual timestamp bounds for the SQL query
            if period_end_time_obj < period_start_time_obj: # Overnight period
                start_dt_query = datetime.combine(today_date, period_start_time_obj)
                # If current time is past midnight but before period_end_time_obj, then the start_dt_query should be yesterday.
                if datetime.now().time() <= period_end_time_obj:
                    start_dt_query = datetime.combine(today_date - timedelta(days=1), period_start_time_obj)
                end_dt_query = datetime.combine(today_date + timedelta(days=1), period_end_time_obj)
            else: # Same-day period
                start_dt_query = datetime.combine(today_date, period_start_time_obj)
                end_dt_query = datetime.combine(today_date, period_end_time_obj)

            query_start_iso = start_dt_query.isoformat()
            query_end_iso = end_dt_query.isoformat()

            # Check if student already had a meal in this specific period (e.g., Breakfast for Breakfast)
            last_meal_in_period_time = get_last_access_time(db_path, student_id, meal_type=current_meal_period, result_type='Access Granted')

            if last_meal_in_period_time and start_dt_query <= last_meal_in_period_time < end_dt_query:
                print(f"[DEBUG - db] Student {student_id} already had {current_meal_period} today at {last_meal_in_period_time.strftime('%H:%M')}. Denying access.")
                return False, f"Already had {current_meal_period} today at {last_meal_in_period_time.strftime('%H:%M')}"

            # Check total granted meals for the entire day (across all meal types) against daily_limit
            # This counts unique meal types, or simply total 'Access Granted' records
            # Let's refine this to count total 'Access Granted' entries within the current day
            # regardless of period for the 'daily_limit' check.
            day_start_iso = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            day_end_iso = datetime.now().replace(hour=23, minute=59, second=59, microsecond=999999).isoformat()

            cursor.execute("""
                SELECT COUNT(*) FROM access_log
                WHERE student_id = ? AND result = 'Access Granted'
                AND timestamp BETWEEN ? AND ?
            """, (student_id, day_start_iso, day_end_iso))
            total_meals_today = cursor.fetchone()[0]

            print(f"[DEBUG - db] Student {student_id} has had {total_meals_today} total meals today. Daily limit is {daily_limit}.")

            if total_meals_today >= daily_limit:
                print(f"[DEBUG - db] Student {student_id} has reached daily meal limit ({daily_limit}). Denying access.")
                # Get time of last meal today for a more informative message
                last_meal_today_time = get_last_access_time(db_path, student_id, result_type='Access Granted')
                last_meal_time_display = "N/A"
                if last_meal_today_time:
                    last_meal_time_display = last_meal_today_time.strftime('%H:%M')

                return False, f"Daily limit reached (last meal at {last_meal_time_display})"
            else:
                print(f"[DEBUG - db] Student {student_id} is allowed meal access for {current_meal_period}. Total meals today: {total_meals_today}/{daily_limit}.")
                return True, current_meal_period # Access granted, return the meal type

        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error in check_meal_limit: {e}.")
            return False, f"Database error: {e}"
        finally:
            if conn: conn.close()
    return False, "Database connection error" # Should not be reached if conn is handled

# --- Data Backup/Restore Helper Functions (Used by Settings Page) ---
# These functions are called by the UI/Settings page to handle the actual DB operations
# during backup and restore.

def export_database_to_temp(db_path, temp_db_path):
    """Exports the current database from db_path to a temporary file at temp_db_path."""
    print(f"[DEBUG - db] export_database_to_temp: Exporting database from {db_path} to {temp_db_path}.")
    try:
        shutil.copy2(db_path, temp_db_path)
        print(f"[DEBUG - db] Database exported successfully to temporary file: {temp_db_path}.")
        return True
    except FileNotFoundError:
        print(f"[DEBUG - db] Error: Database file not found at {db_path} during export.")
        return False
    except Exception as e:
        print(f"[DEBUG - db] Error exporting database to temporary file: {e}.")
        return False

def import_database_from_temp(db_path, temp_db_path):
    """Imports a database from a temporary file at temp_db_path, replacing the current one at db_path."""
    print(f"[DEBUG - db] import_database_from_temp: Importing database from {temp_db_path} to {db_path}.")
    try:
        db_dir = os.path.dirname(db_path)
        os.makedirs(db_dir, exist_ok=True)
        shutil.copy2(temp_db_path, db_path)
        print(f"[DEBUG - db] Database imported successfully from temporary file: {temp_db_path}.")
        return True
    except FileNotFoundError:
        print(f"[DEBUG - db] Error: Temporary database file not found at {temp_db_path} during import.")
        return False
    except Exception as e:
        print(f"[DEBUG - db] Error importing database from temporary file: {e}.")
        return False

def delete_all_admins(db_path):
    """Deletes all admin accounts from the database at the given path."""
    print(f"[DEBUG - db] delete_all_admins: Called using DB: {db_path}.")
    conn = get_db_connection(db_path)
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM admins")
            conn.commit()
            deleted_count = cursor.rowcount
            print(f"[DEBUG - db] Deleted {deleted_count} admin accounts successfully.")
            return True
        except sqlite3.Error as e:
            print(f"[DEBUG - db] Database error deleting all admins: {e}")
            return False
        finally:
            if conn: conn.close()
    return False
