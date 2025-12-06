# ui/settings_page.py
# This module contains the GUI class for the Settings page,
# managing meal time settings and data backup/restore,
# allowing admin credential changes, and now managing sound files.
# It is refactored to accept data paths externally.

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import os
# Removed zipfile # For backup/restore zipping
# Removed shutil # For backup/restore file operations
import re # For time format validation
from datetime import time as dt_time # Import time specifically for parsing

# Import necessary functions from other modules
# We need database functions for settings and admin management
# These functions now require the db_path
from db.database import (
    save_setting, load_settings, # Settings functions
    find_admin_by_username, check_password, update_admin_credentials, # Admin functions
    # Removed export_database_to_temp, import_database_from_temp, delete_all_admins # Database operations for backup/restore
)
# Removed encryption functions for backup/restore
# from utils.encryption import encrypt_file, decrypt_file, derive_key

# Removed load_known_faces from face_recognition logic as it was primarily for restore
# from logic.face_recognition import load_known_faces # To reload faces after restoring data


# --- Configuration and Paths ---
# Removed base_path, KNOWN_FACES_DIR, PICKLE_CACHE_DIR, PICKLE_ENCODINGS_FILE, PICKLE_IDS_FILE.
# These paths will be passed to the Setting...


class SettingsPage(tk.Frame):
    """
    GUI for the Settings page.
    Allows admins to configure meal times, manage admin credentials,
    and change sound files.
    """
    def __init__(self, parent, controller, db_path, known_faces_dir, sound_assets_dir):
        super().__init__(parent)
        self.controller = controller # Reference to the main app controller
        self.db_path = db_path # Store the database file path
        self.known_faces_dir = known_faces_dir # Store the known faces directory (still needed for add student page, not backup here)
        self.sound_assets_dir = sound_assets_dir # Store the sound assets directory for sound management
        print(f"[DEBUG - SettingsPage] Initializing with DB Path: {self.db_path}, Known Faces Dir: {self.known_faces_dir}, Sound Assets Dir: {self.sound_assets_dir}")

        self.create_widgets()


    def create_widgets(self):
        """Creates and lays out the widgets for the Settings page."""
        # Configure grid layout for the main frame
        self.grid_columnconfigure(0, weight=1) # Single column
        self.grid_rowconfigure(0, weight=0) # For section titles
        self.grid_rowconfigure(1, weight=1) # For content frames

        # Main notebook for tabs (Meal Settings, Admin, Sounds)
        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        # --- Meal Time Settings Tab ---
        self.meal_settings_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.meal_settings_frame, text="Meal Times & Limits")
        self.create_meal_settings_widgets(self.meal_settings_frame)

        # --- Admin Credentials Tab ---
        self.admin_settings_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.admin_settings_frame, text="Admin Credentials")
        self.create_admin_settings_widgets(self.admin_settings_frame)

        # --- Sound Settings Tab ---
        self.sound_settings_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(self.sound_settings_frame, text="Sound Settings")
        self.create_sound_settings_widgets(self.sound_settings_frame)


    def create_meal_settings_widgets(self, parent_frame):
        """Creates widgets for meal time settings."""
        parent_frame.grid_columnconfigure(0, weight=1) # Labels
        parent_frame.grid_columnconfigure(1, weight=1) # Entries
        parent_frame.grid_columnconfigure(2, weight=1) # Save button

        ttk.Label(parent_frame, text="Configure Daily Meal Times and Limits", font=("Arial", 12, "bold")).grid(row=0, column=0, columnspan=3, pady=(0, 15), sticky="w")

        # Breakfast
        ttk.Label(parent_frame, text="Breakfast Time (HH:MM-HH:MM):").grid(row=1, column=0, sticky="w", pady=5)
        self.breakfast_entry = ttk.Entry(parent_frame)
        self.breakfast_entry.grid(row=1, column=1, sticky="ew", padx=5, pady=5)
        self.breakfast_entry.insert(0, "07:00-09:00") # Default value

        # Lunch
        ttk.Label(parent_frame, text="Lunch Time (HH:MM-HH:MM):").grid(row=2, column=0, sticky="w", pady=5)
        self.lunch_entry = ttk.Entry(parent_frame)
        self.lunch_entry.grid(row=2, column=1, sticky="ew", padx=5, pady=5)
        self.lunch_entry.insert(0, "12:00-14:00") # Default value

        # Dinner
        ttk.Label(parent_frame, text="Dinner Time (HH:MM-HH:MM):").grid(row=3, column=0, sticky="w", pady=5)
        self.dinner_entry = ttk.Entry(parent_frame)
        self.dinner_entry.grid(row=3, column=1, sticky="ew", padx=5, pady=5)
        self.dinner_entry.insert(0, "18:00-20:00") # Default value

        # Daily Limit
        ttk.Label(parent_frame, text="Daily Meal Limit per Student:").grid(row=4, column=0, sticky="w", pady=5)
        self.limit_entry = ttk.Entry(parent_frame)
        self.limit_entry.grid(row=4, column=1, sticky="ew", padx=5, pady=5)
        self.limit_entry.insert(0, "1") # Default value

        # Save Button
        ttk.Button(parent_frame, text="Save Meal Settings", command=self.save_meal_settings).grid(row=5, column=0, columnspan=3, pady=20)


    def create_admin_settings_widgets(self, parent_frame):
        """Creates widgets for admin credentials settings."""
        parent_frame.grid_columnconfigure(0, weight=1)
        parent_frame.grid_columnconfigure(1, weight=1)

        ttk.Label(parent_frame, text="Change Admin Credentials", font=("Arial", 12, "bold")).grid(row=0, column=0, columnspan=2, pady=(0, 15), sticky="w")

        ttk.Label(parent_frame, text="Current Username:").grid(row=1, column=0, sticky="w", pady=5)
        self.current_username_label = ttk.Label(parent_frame, text="[Loading...]")
        self.current_username_label.grid(row=1, column=1, sticky="w", padx=5, pady=5)

        ttk.Label(parent_frame, text="New Username (optional):").grid(row=2, column=0, sticky="w", pady=5)
        self.new_username_entry = ttk.Entry(parent_frame)
        self.new_username_entry.grid(row=2, column=1, sticky="ew", padx=5, pady=5)

        ttk.Label(parent_frame, text="New Password (optional):").grid(row=3, column=0, sticky="w", pady=5)
        self.new_password_entry = ttk.Entry(parent_frame, show="*")
        self.new_password_entry.grid(row=3, column=1, sticky="ew", padx=5, pady=5)

        ttk.Label(parent_frame, text="Confirm New Password:").grid(row=4, column=0, sticky="w", pady=5)
        self.confirm_new_password_entry = ttk.Entry(parent_frame, show="*")
        self.confirm_new_password_entry.grid(row=4, column=1, sticky="ew", padx=5, pady=5)

        ttk.Label(parent_frame, text="Current Password (required to save changes):").grid(row=5, column=0, sticky="w", pady=5)
        self.current_password_entry = ttk.Entry(parent_frame, show="*")
        self.current_password_entry.grid(row=5, column=1, sticky="ew", padx=5, pady=5)

        ttk.Button(parent_frame, text="Update Admin Credentials", command=self.update_admin_credentials).grid(row=6, column=0, columnspan=2, pady=20)


    # Removed create_backup_restore_widgets
    # def create_backup_restore_widgets(self, parent_frame):
    #     """Creates widgets for data backup and restore."""
    #     parent_frame.grid_columnconfigure(0, weight=1)
    #     parent_frame.grid_columnconfigure(1, weight=1)
    #     parent_frame.grid_columnconfigure(2, weight=1)
    #
    #     ttk.Label(parent_frame, text="Backup and Restore Application Data", font=("Arial", 12, "bold")).grid(row=0, column=0, columnspan=3, pady=(0, 15), sticky="w")
    #
    #     ttk.Label(parent_frame, text="Backup Data:").grid(row=1, column=0, sticky="w", pady=5)
    #     ttk.Button(parent_frame, text="Create Backup", command=self.create_backup).grid(row=1, column=1, columnspan=2, sticky="ew", padx=5, pady=5)
    #
    #     ttk.Label(parent_frame, text="Restore Data:").grid(row=2, column=0, sticky="w", pady=5)
    #     ttk.Button(parent_frame, text="Restore From Backup", command=self.restore_from_backup).grid(row=2, column=1, columnspan=2, sticky="ew", padx=5, pady=5)
    #
    #     ttk.Label(parent_frame, text="Encryption Password (for backup/restore):").grid(row=3, column=0, sticky="w", pady=5)
    #     self.encryption_password_entry = ttk.Entry(parent_frame, show="*")
    #     self.encryption_password_entry.grid(row=3, column=1, columnspan=2, sticky="ew", padx=5, pady=5)
    #
    #     ttk.Label(parent_frame, text="(Optional, but highly recommended for secure backups)").grid(row=4, column=0, columnspan=3, sticky="w", padx=5, pady=2)


    def create_sound_settings_widgets(self, parent_frame):
        """Creates widgets for sound file settings."""
        parent_frame.grid_columnconfigure(0, weight=1)
        parent_frame.grid_columnconfigure(1, weight=2)
        parent_frame.grid_columnconfigure(2, weight=0) # Button column

        ttk.Label(parent_frame, text="Configure Sound Files", font=("Arial", 12, "bold")).grid(row=0, column=0, columnspan=3, pady=(0, 15), sticky="w")

        # Granted Sound
        ttk.Label(parent_frame, text="Access Granted Sound (.wav):").grid(row=1, column=0, sticky="w", pady=5)
        self.granted_sound_label = ttk.Label(parent_frame, text="[Loading...]", wraplength=300) # Increased wraplength
        self.granted_sound_label.grid(row=1, column=1, sticky="ew", padx=5, pady=5)
        ttk.Button(parent_frame, text="Browse", command=lambda: self.browse_and_set_sound('granted')).grid(row=1, column=2, padx=5, pady=5)

        # Denied Sound
        ttk.Label(parent_frame, text="Access Denied Sound (.wav):").grid(row=2, column=0, sticky="w", pady=5)
        self.denied_sound_label = ttk.Label(parent_frame, text="[Loading...]", wraplength=300) # Increased wraplength
        self.denied_sound_label.grid(row=2, column=1, sticky="ew", padx=5, pady=5)
        ttk.Button(parent_frame, text="Browse", command=lambda: self.browse_and_set_sound('denied')).grid(row=2, column=2, padx=5, pady=5)


    def load_meal_settings(self):
        """Loads and displays meal settings from the database."""
        print("[DEBUG - SettingsPage] Loading meal settings...")
        settings = load_settings(self.db_path)
        print(f"[DEBUG - SettingsPage] Loaded settings: {settings}") # Debug print

        self.breakfast_entry.delete(0, tk.END)
        self.breakfast_entry.insert(0, settings.get("breakfast", "07:00-09:00"))

        self.lunch_entry.delete(0, tk.END)
        self.lunch_entry.insert(0, settings.get("lunch", "12:00-14:00"))

        self.dinner_entry.delete(0, tk.END)
        self.dinner_entry.insert(0, settings.get("dinner", "18:00-20:00"))

        self.limit_entry.delete(0, tk.END)
        self.limit_entry.insert(0, settings.get("limit", "1"))
        print("[DEBUG - SettingsPage] Meal settings loaded into UI.")


    def save_meal_settings(self):
        """Saves meal settings to the database."""
        print("[DEBUG - SettingsPage] Saving meal settings...")
        breakfast_time = self.breakfast_entry.get().strip()
        lunch_time = self.lunch_entry.get().strip()
        dinner_time = self.dinner_entry.get().strip()
        daily_limit = self.limit_entry.get().strip()

        # Validate time format (HH:MM-HH:MM)
        time_pattern = r"^\d{2}:\d{2}-\d{2}:\d{2}$"
        if not re.match(time_pattern, breakfast_time) or \
           not re.match(time_pattern, lunch_time) or \
           not re.match(time_pattern, dinner_time):
            messagebox.showerror("Input Error", "Meal times must be in HH:MM-HH:MM format (e.g., 07:00-09:00).", parent=self)
            return

        # Validate daily limit
        try:
            limit_int = int(daily_limit)
            if limit_int < 0: # Allow negative for 'unlimited' or specific logic, but warn if non-sensical
                response = messagebox.askyesno("Warning", "A negative daily limit will be treated as unlimited. Continue?", parent=self)
                if not response:
                    return
        except ValueError:
            messagebox.showerror("Input Error", "Daily meal limit must be a number.", parent=self)
            return

        # Save each setting
        success = True
        if not save_setting(self.db_path, "breakfast", breakfast_time):
            success = False
        if not save_setting(self.db_path, "lunch", lunch_time):
            success = False
        if not save_setting(self.db_path, "dinner", dinner_time):
            success = False
        if not save_setting(self.db_path, "limit", daily_limit):
            success = False

        if success:
            messagebox.showinfo("Success", "Meal settings saved successfully!", parent=self)
            print("[DEBUG - SettingsPage] Meal settings saved successfully.")
        else:
            messagebox.showerror("Error", "Failed to save meal settings. Check console for details.", parent=self)
            print("[DEBUG - SettingsPage] Failed to save meal settings.")


    def load_admin_credentials_display(self):
        """Loads and displays the current admin username."""
        print("[DEBUG - SettingsPage] Loading admin credentials display...")
        if self.controller.logged_in_admin:
            username = self.controller.logged_in_admin.get('username', 'N/A')
            self.current_username_label.config(text=username)
            print(f"[DEBUG - SettingsPage] Displaying admin username: {username}")
        else:
            self.current_username_label.config(text="Not logged in")
            print("[DEBUG - SettingsPage] Not logged in, cannot display admin username.")

    def update_admin_credentials(self):
        """Handles updating admin username and/or password."""
        print("[DEBUG - SettingsPage] Attempting to update admin credentials.")
        current_username = self.controller.logged_in_admin.get('username')
        current_password_input = self.current_password_entry.get()
        new_username = self.new_username_entry.get().strip()
        new_password = self.new_password_entry.get()
        confirm_new_password = self.confirm_new_password_entry.get()

        if not current_password_input:
            messagebox.showwarning("Input Error", "Current password is required to update credentials.", parent=self)
            return

        # Retrieve admin info from DB to check current password
        admin_info = find_admin_by_username(self.db_path, current_username)
        if not admin_info or not check_password(admin_info['password_hash'], current_password_input):
            messagebox.showerror("Authentication Error", "Incorrect current password.", parent=self)
            return

        # Validate new password if provided
        if new_password:
            if new_password != confirm_new_password:
                messagebox.showwarning("Input Error", "New passwords do not match.", parent=self)
                return
            if len(new_password) < 6:
                messagebox.showwarning("Input Error", "New password must be at least 6 characters long.", parent=self)
                return

        # If new_username is empty, don't change username
        username_to_update = new_username if new_username else current_username

        # If both new_username and new_password are empty, nothing to update
        if not new_username and not new_password:
            messagebox.showinfo("No Changes", "No new username or password provided.", parent=self)
            return

        # Perform the update
        if update_admin_credentials(self.db_path, current_username, username_to_update, new_password):
            messagebox.showinfo("Success", "Admin credentials updated successfully! You will need to log in again if username was changed.", parent=self)
            print("[DEBUG - SettingsPage] Admin credentials updated successfully.")
            # Clear fields
            self.new_username_entry.delete(0, tk.END)
            self.new_password_entry.delete(0, tk.END)
            self.confirm_new_password_entry.delete(0, tk.END)
            self.current_password_entry.delete(0, tk.END)
            self.load_admin_credentials_display() # Refresh displayed username
            # If username was changed, force logout to re-authenticate with new username
            if new_username and new_username != current_username:
                self.controller.logout()
        else:
            messagebox.showerror("Error", "Failed to update admin credentials. Check console for details (e.g., username already taken).", parent=self)
            print("[DEBUG - SettingsPage] Failed to update admin credentials.")


    # Removed create_backup function
    # def create_backup(self):
    #     """Creates a zip archive backup of the database and known faces directory."""
    #     print("[DEBUG - SettingsPage] Initiating backup process.")
    #     backup_password = self.encryption_password_entry.get()
    #     if not backup_password:
    #         messagebox.showwarning("Input Required", "Please enter an encryption password for the backup.", parent=self)
    #         return
    #
    #     backup_dir = filedialog.askdirectory(title="Select Directory to Save Backup")
    #     if not backup_dir:
    #         print("[DEBUG - SettingsPage] Backup cancelled by user (no directory selected).")
    #         return
    #
    #     timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    #     backup_zip_name = f"StudentMealApp_Backup_{timestamp}.zip"
    #     backup_zip_path = os.path.join(backup_dir, backup_zip_name)
    #
    #     temp_dir = os.path.join(self.controller.app_data_dir, 'temp_backup_data')
    #     os.makedirs(temp_dir, exist_ok=True)
    #     temp_db_path = os.path.join(temp_dir, os.path.basename(self.db_path))
    #     temp_faces_dir = os.path.join(temp_dir, os.path.basename(self.known_faces_dir))
    #
    #     try:
    #         # 1. Export current database to temp location
    #         if not export_database_to_temp(self.db_path, temp_db_path):
    #             messagebox.showerror("Backup Error", "Failed to copy database for backup.", parent=self)
    #             return
    #
    #         # 2. Copy known_faces_dir to temp location
    #         if os.path.exists(self.known_faces_dir):
    #             if os.path.exists(temp_faces_dir):
    #                 shutil.rmtree(temp_faces_dir) # Clean up old temp if exists
    #             shutil.copytree(self.known_faces_dir, temp_faces_dir)
    #             print(f"[DEBUG - SettingsPage] Copied known faces to temporary directory: {temp_faces_dir}.")
    #         else:
    #             print("[DEBUG - SettingsPage] Known faces directory not found, skipping face data backup.")
    #
    #         # 3. Create zip archive from temp directory
    #         # Make sure temp_dir is the *base* directory for zipping
    #         # The zip file will contain 'data/students.db' and 'known_faces/' relative to the temp_dir
    #         shutil.make_archive(backup_zip_path.replace(".zip", ""), 'zip', root_dir=os.path.dirname(temp_dir), base_dir=os.path.basename(temp_dir))
    #         # Rename the zip file to include .zip extension properly if make_archive adds it or not
    #         if not backup_zip_path.endswith(".zip"):
    #             os.rename(backup_zip_path, backup_zip_path + ".zip") # Ensure .zip extension
    #         print(f"[DEBUG - SettingsPage] Created unencrypted zip archive at {backup_zip_path}.")
    #
    #
    #         # 4. Encrypt the zip archive
    #         encrypted_backup_path = backup_zip_path + ".enc"
    #         if encrypt_file(backup_zip_path, encrypted_backup_path, backup_password):
    #             print(f"[DEBUG - SettingsPage] Encrypted backup successfully to: {encrypted_backup_path}.")
    #             os.remove(backup_zip_path) # Delete unencrypted zip after encryption
    #             messagebox.showinfo("Backup Success", f"Application data backed up successfully to:\n{encrypted_backup_path}", parent=self)
    #         else:
    #             messagebox.showerror("Backup Error", "Failed to encrypt backup file.", parent=self)
    #             # Don't delete the unencrypted zip if encryption failed
    #             print(f"[DEBUG - SettingsPage] Encryption failed. Unencrypted backup remains at: {backup_zip_path}")
    #
    #
    #     except Exception as e:
    #         messagebox.showerror("Backup Error", f"An error occurred during backup: {e}", parent=self)
    #         print(f"[DEBUG - SettingsPage] Error during backup process: {e}")
    #     finally:
    #         # Clean up temporary directory
    #         if os.path.exists(temp_dir):
    #             shutil.rmtree(temp_dir)
    #             print(f"[DEBUG - SettingsPage] Cleaned up temporary backup directory: {temp_dir}.")


    # Removed restore_from_backup function
    # def restore_from_backup(self):
    #     """Restores application data from an encrypted zip archive."""
    #     print("[DEBUG - SettingsPage] Initiating restore process.")
    #     restore_password = self.encryption_password_entry.get()
    #     if not restore_password:
    #         messagebox.showwarning("Input Required", "Please enter the encryption password for the backup.", parent=self)
    #         return
    #
    #     backup_file_path = filedialog.askopenfilename(
    #         title="Select Encrypted Backup File (.zip.enc)",
    #         filetypes=[("Encrypted Zip Files", "*.zip.enc")]
    #     )
    #     if not backup_file_path:
    #         print("[DEBUG - SettingsPage] Restore cancelled by user (no file selected).")
    #         return
    #
    #     temp_encrypted_path = os.path.join(self.controller.app_data_dir, 'temp_restore_encrypted.zip.enc')
    #     temp_decrypted_path = os.path.join(self.controller.app_data_dir, 'temp_restore_decrypted.zip')
    #     temp_restore_dir = os.path.join(self.controller.app_data_dir, 'temp_restored_data')
    #
    #     try:
    #         # 1. Copy the selected backup file to a temporary location
    #         shutil.copy2(backup_file_path, temp_encrypted_path)
    #         print(f"[DEBUG - SettingsPage] Copied backup to temporary encrypted path: {temp_encrypted_path}.")
    #
    #         # 2. Decrypt the backup file
    #         decrypted_data = decrypt_file(temp_encrypted_path, restore_password)
    #         if decrypted_data is None:
    #             messagebox.showerror("Restore Error", "Failed to decrypt backup file. Incorrect password or corrupted file.", parent=self)
    #             return
    #
    #         with open(temp_decrypted_path, 'wb') as f:
    #             f.write(decrypted_data)
    #         print(f"[DEBUG - SettingsPage] Decrypted backup successfully to: {temp_decrypted_path}.")
    #
    #         # 3. Extract the zip archive to a temporary directory
    #         if os.path.exists(temp_restore_dir):
    #             shutil.rmtree(temp_restore_dir)
    #         with zipfile.ZipFile(temp_decrypted_path, 'r') as zip_ref:
    #             zip_ref.extractall(temp_restore_dir)
    #         print(f"[DEBUG - SettingsPage] Extracted backup to temporary directory: {temp_restore_dir}.")
    #
    #         response = messagebox.askyesno("Confirm Restore", "Restoring will overwrite all existing student data, admin accounts, and settings. Are you sure?", parent=self)
    #         if not response:
    #             print("[DEBUG - SettingsPage] Restore cancelled by user confirmation.")
    #             return
    #
    #         # Stop recognition threads to release DB/file locks before overwriting
    #         print("[DEBUG - SettingsPage] Stopping all active recognition and log refresh processes before restore.")
    #         if "Home" in self.controller.pages and hasattr(self.controller.pages["Home"], 'stop_face_recognition'):
    #             self.controller.pages["Home"].stop_face_recognition()
    #         if "AddStudent" in self.controller.pages and hasattr(self.controller.pages["AddStudent"], 'stop_camera'):
    #             self.controller.pages["AddStudent"].stop_camera()
    #         if "AccessLog" in self.controller.pages and hasattr(self.controller.pages["AccessLog"], 'stop_auto_refresh'):
    #             self.controller.pages["AccessLog"].stop_auto_refresh()
    #         # Also cancel daily refresh in app controller
    #         if hasattr(self.controller, '_daily_refresh_job') and self.controller._daily_refresh_job:
    #              self.controller.after_cancel(self.controller._daily_refresh_job)
    #              self.controller._daily_refresh_job = None
    #              print("[DEBUG - SettingsPage] AppController daily refresh job cancelled.")
    #
    #
    #         # 4. Overwrite existing data with restored data
    #         # Delete current known_faces_dir contents (but keep the directory itself)
    #         if os.path.exists(self.known_faces_dir):
    #             for item in os.listdir(self.known_faces_dir):
    #                 item_path = os.path.join(self.known_faces_dir, item)
    #                 if os.path.isfile(item_path):
    #                     os.remove(item_path)
    #                 elif os.path.isdir(item_path):
    #                     shutil.rmtree(item_path)
    #             print(f"[DEBUG - SettingsPage] Cleared existing known faces directory: {self.known_faces_dir}.")
    #         else:
    #             os.makedirs(self.known_faces_dir, exist_ok=True) # Recreate if it was missing
    #             print(f"[DEBUG - SettingsPage] Recreated known faces directory: {self.known_faces_dir}.")
    #
    #
    #         # Copy restored faces (if any)
    #         restored_faces_path = os.path.join(temp_restore_dir, os.path.basename(self.known_faces_dir))
    #         if os.path.exists(restored_faces_path):
    #             # Copy contents from restored_faces_path to self.known_faces_dir
    #             for item in os.listdir(restored_faces_path):
    #                 s = os.path.join(restored_faces_path, item)
    #                 d = os.path.join(self.known_faces_dir, item)
    #                 if os.path.isdir(s):
    #                     shutil.copytree(s, d, dirs_exist_ok=True)
    #                 else:
    #                     shutil.copy2(s, d)
    #             print(f"[DEBUG - SettingsPage] Copied restored face data from {restored_faces_path} to {self.known_faces_dir}.")
    #         else:
    #             print("[DEBUG - SettingsPage] No known faces data found in backup to restore.")
    #
    #         # Import the database file
    #         restored_db_path_in_temp = os.path.join(temp_restore_dir, 'data', os.path.basename(self.db_path))
    #         if not import_database_from_temp(self.db_path, restored_db_path_in_temp):
    #             messagebox.showerror("Restore Error", "Failed to import database file during restore. Data might be corrupted or incomplete.", parent=self)
    #             return
    #
    #
    #         messagebox.showinfo("Restore Success", "Application data restored successfully! The application will now restart.", parent=self)
    #         print("[DEBUG - SettingsPage] Application data restored successfully. Restarting application...")
    #
    #         # --- Critical: Restart the application gracefully ---
    #         # This is important to reload all data (students, admins, settings)
    #         # and re-initialize components with the new restored data.
    #         # A simple way to achieve a "restart" is to log out and then re-login as admin
    #         # which forces recreation of the main layout and data loading.
    #         self.controller.logout() # This logs out and calls show_login_page
    #         # After logout, the user will see the login page.
    #         # If the admin account was overwritten by the restore, they will use the restored admin credentials.
    #         # If no admin exists after restore (e.g., restoring an empty DB), the setup page will appear.
    #         # A more robust "restart" would involve sys.executable and os.execl, but logout/login is simpler for Tkinter.
    #
    #
    #     except Exception as e:
    #         messagebox.showerror("Restore Error", f"An error occurred during restore: {e}", parent=self)
    #         print(f"[DEBUG - SettingsPage] Error during restore process: {e}")
    #     finally:
    #         # Clean up temporary files/directories
    #         if os.path.exists(temp_encrypted_path):
    #             os.remove(temp_encrypted_path)
    #             print(f"[DEBUG - SettingsPage] Cleaned up temporary encrypted file: {temp_encrypted_path}.")
    #         if os.path.exists(temp_decrypted_path):
    #             os.remove(temp_decrypted_path)
    #             print(f"[DEBUG - SettingsPage] Cleaned up temporary decrypted file: {temp_decrypted_path}.")
    #         if os.path.exists(temp_restore_dir):
    #             shutil.rmtree(temp_restore_dir)
    #             print(f"[DEBUG - SettingsPage] Cleaned up temporary restore directory: {temp_restore_dir}.")


    def load_sound_paths_display(self):
        """Loads and displays the current paths of granted and denied sound files."""
        print("[DEBUG - SettingsPage] Loading sound paths display...")
        # Get the actual paths from the application's sound assets directory
        granted_path = os.path.join(self.sound_assets_dir, 'granted.wav')
        denied_path = os.path.join(self.sound_assets_dir, 'denied.wav')

        # Check if files exist and display path, otherwise show 'Not Found'
        self.granted_sound_label.config(text=granted_path if os.path.exists(granted_path) else "Not Found (Click Browse to set)")
        self.denied_sound_label.config(text=denied_path if os.path.exists(denied_path) else "Not Found (Click Browse to set)")

        print(f"[DEBUG - SettingsPage] Displaying granted sound path: {self.granted_sound_label.cget('text')}")
        print(f"[DEBUG - SettingsPage] Displaying denied sound path: {self.denied_sound_label.cget('text')}")


    def browse_and_set_sound(self, sound_type):
        """
        Opens a file dialog to select a new sound file and copies it
        to the application's sound assets directory.
        sound_type: 'granted' or 'denied'
        """
        print(f"[DEBUG - SettingsPage] Browsing for new {sound_type} sound file.")
        new_sound_file_path = filedialog.askopenfilename(
            title=f"Select New {sound_type.capitalize()} Sound File",
            filetypes=[("WAV files", "*.wav"), ("All files", "*.*")] # Only allow WAV for now
        )

        if not new_sound_file_path:
            print(f"[DEBUG - SettingsPage] {sound_type.capitalize()} sound selection cancelled.")
            return # User cancelled

        target_path = os.path.join(self.sound_assets_dir, f'{sound_type}.wav')
        
        try:
            # Ensure the sound_assets_dir exists
            os.makedirs(self.sound_assets_dir, exist_ok=True)
            
            # Copy the new sound file, overwriting the old one
            shutil.copy2(new_sound_file_path, target_path)
            print(f"[DEBUG - SettingsPage] Successfully copied new sound file to: {target_path}") # Debug print

            messagebox.showinfo("Success", f"{sound_type.capitalize()} sound updated successfully!\nThe new sound will be used immediately.", parent=self)
            print(f"[DEBUG - SettingsPage] {sound_type.capitalize()} sound updated successfully.") # Debug print

            # Update the displayed path in the UI
            self.load_sound_paths_display()

        except Exception as e:
            messagebox.showerror("Error", f"Failed to update {sound_type} sound file: {e}", parent=self)
            print(f"[DEBUG - SettingsPage] Error updating {sound_type} sound file: {e}") # Debug print


    # --- Page Lifecycle Methods ---
    # These methods are called by the controller when switching pages

    def on_show(self):
        """Called when the page is shown."""
        print("[DEBUG - SettingsPage] SettingsPage shown.") # Debug print
        self.load_meal_settings() # Load meal settings when the page is shown
        self.load_admin_credentials_display() # Load and display current admin username
        self.load_sound_paths_display() # Load and display sound paths when the page is shown


    def on_hide(self):
        """Called when the page is hidden."""
        print("[DEBUG - SettingsPage] SettingsPage hidden.") # Debug print
        # No specific cleanup needed when hiding
