# app_controller.py
# This module contains the main application class (StudentMealApp)
# which will manage the different UI pages and background tasks.
# It now handles centralized data path management and more robust sound file copying.

import tkinter as tk
from tkinter import ttk, messagebox
import threading
from datetime import datetime, timedelta, time as dt_time # Import time as dt_time
import time
import os
import sys
import shutil

# Import database initialization and admin check
from db.database import (
    initialize_database, admin_exists, refresh_daily_meal_access,
    find_admin_by_username # Also need find_admin_by_username here for login
)

# Import face recognition and capture functions
from logic.face_recognition import load_known_faces

# Import utility functions
from utils.sound import play_sound

# Import UI pages (ensure these imports match your file structure)
from ui.login import AdminLoginPage
from ui.admin_setup import InitialAdminSetupPage
from ui.home_page import HomePage
from ui.add_student_page import AddStudentPage
from ui.access_log_page import AccessLogPage
from ui.settings_page import SettingsPage


class StudentMealApp(tk.Tk):
    """
    Main application class for the Student Meal Face Recognition System.
    Manages UI pages, data paths, and background tasks.
    """
    def __init__(self):
        super().__init__()
        self.title("Student Meal Face Recognition System")
        self.geometry("1000x700") # Increased default size
        self.protocol("WM_DELETE_WINDOW", self.on_closing) # Handle window closing event

        # --- Centralized Data Path Management ---
        self.app_data_dir = self.get_user_app_data_dir("StudentMealApp")
        self.database_file = os.path.join(self.app_data_dir, 'data', 'students.db')
        self.known_faces_dir = os.path.join(self.app_data_dir, 'known_faces')
        self.sound_assets_dir = os.path.join(self.app_data_dir, 'assets', 'sounds')

        print(f"[DEBUG - AppController] Application Data Directory: {self.app_data_dir}")
        print(f"[DEBUG - AppController] Database File: {self.database_file}")
        print(f"[DEBUG - AppController] Known Faces Directory: {self.known_faces_dir}")
        print(f"[DEBUG - AppController] Sound Assets Directory: {self.sound_assets_dir}")

        # Ensure directories exist
        os.makedirs(os.path.dirname(self.database_file), exist_ok=True)
        os.makedirs(self.known_faces_dir, exist_ok=True)
        os.makedirs(self.sound_assets_dir, exist_ok=True)

        # Initialize database (create tables if they don't exist)
        initialize_database(self.database_file)

        self.logged_in_admin = None # Stores info about the currently logged-in admin
        self.pages = {} # Dictionary to hold instances of different pages
        self.current_page = None

        self._daily_refresh_job = None # To hold the ID of the scheduled daily refresh job

        self.check_initial_setup_and_login()
        self.copy_default_sounds() # Ensure default sounds are present after setup check
        self._schedule_daily_refresh() # Schedule the daily log cleanup


    def get_user_app_data_dir(self, app_name):
        """
        Determines the appropriate application data directory based on the OS.
        On Windows: %APPDATA% or %LOCALAPPDATA%
        On macOS: ~/Library/Application Support/
        On Linux: ~/.local/share/ or ~/.config/
        """
        if sys.platform == "win32":
            # Prefer LOCALAPPDATA for larger files like images if APPDATA isn't explicitly preferred
            # or use APPDATA for roaming profiles if data should follow user
            # Let's use LOCALAPPDATA for this app's data as it can be large
            app_data = os.getenv('LOCALAPPDATA')
            if not app_data: # Fallback if LOCALAPPDATA not set
                app_data = os.path.expanduser("~") # User's home directory
            return os.path.join(app_data, app_name)
        elif sys.platform == "darwin": # macOS
            return os.path.join(os.path.expanduser("~/Library/Application Support"), app_name)
        else: # Linux and other Unix-like systems
            # XDG Base Directory Specification
            xdg_data_home = os.getenv('XDG_DATA_HOME')
            if xdg_data_home:
                return os.path.join(xdg_data_home, app_name)
            else:
                return os.path.join(os.path.expanduser("~/.local/share"), app_name)


    def copy_default_sounds(self):
        """
        Copies default sound files (granted.wav, denied.wav) to the sound assets directory
        if they don't already exist there.
        """
        # Get the directory where the current script (app_controller.py) is located
        current_script_dir = os.path.dirname(os.path.abspath(__file__))
        # Construct the path to the 'assets/sounds' directory relative to the script's location
        default_sounds_source_dir = os.path.join(current_script_dir, 'assets', 'sounds')

        granted_src = os.path.join(default_sounds_source_dir, 'granted.wav')
        denied_src = os.path.join(default_sounds_source_dir, 'denied.wav')

        granted_dest = os.path.join(self.sound_assets_dir, 'granted.wav')
        denied_dest = os.path.join(self.sound_assets_dir, 'denied.wav')

        # Ensure the sound_assets_dir exists
        os.makedirs(self.sound_assets_dir, exist_ok=True)

        if not os.path.exists(granted_dest) and os.path.exists(granted_src):
            try:
                shutil.copy2(granted_src, granted_dest)
                print(f"[DEBUG - AppController] Copied default granted.wav to {granted_dest}.")
            except Exception as e:
                print(f"[DEBUG - AppController] Error copying default granted.wav: {e}.")
        else:
             print(f"[DEBUG - AppController] Default granted.wav already exists or source not found. ({granted_dest})")

        if not os.path.exists(denied_dest) and os.path.exists(denied_src):
            try:
                shutil.copy2(denied_src, denied_dest)
                print(f"[DEBUG - AppController] Copied default denied.wav to {denied_dest}.")
            except Exception as e:
                print(f"[DEBUG - AppController] Error copying default denied.wav: {e}.")
        else:
             print(f"[DEBUG - AppController] Default denied.wav already exists or source not found. ({denied_dest})")


    def check_initial_setup_and_login(self):
        """
        Checks if an admin account exists. If not, prompts for initial setup.
        Otherwise, displays the login page.
        """
        if not admin_exists(self.database_file): # Pass db_path
            print("[DEBUG - AppController] No admin found. Displaying initial admin setup page.")
            InitialAdminSetupPage(self, self.database_file) # Pass db_path
        else:
            print("[DEBUG - AppController] Admin exists. Displaying login page.")
            self.show_login_page(self.database_file) # Pass db_path


    def show_login_page(self, db_path):
        """Displays the Admin Login page."""
        AdminLoginPage(self, db_path, self.on_admin_login_success) # Pass db_path


    def on_admin_login_success(self, admin_info):
        """Callback function after successful admin login."""
        self.logged_in_admin = admin_info
        print(f"[DEBUG - AppController] Admin '{self.logged_in_admin.get('username')}' logged in.")
        self.create_main_app_layout() # Create the main app layout (sidebar, pages)
        # Removed the redundant load_known_faces_instance() call here.
        # It's now handled only within HomePage's __init__ and on_show, and by AddStudentPage after changes.
        # The primary loading happens when HomePage is initialized.

        # Optionally start recognition automatically (still need to explicitly call start_face_recognition)
        # if "Home" in self.pages:
        #     self.pages["Home"].start_face_recognition()


    def create_main_app_layout(self):
        """Creates the main application layout with sidebar and page frame."""
        print("[DEBUG - AppController] Creating main application layout.")
        # Clear any previous layout if called after login
        for widget in self.winfo_children():
            widget.destroy()
        print("[DEBUG - AppController] Existing widgets destroyed.")

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0) # Sidebar column (fixed width)
        self.grid_columnconfigure(1, weight=1) # Main content area (expands)

        self.create_sidebar()

        # Main content area for pages
        self.main_content_frame = ttk.Frame(self)
        self.main_content_frame.grid(row=0, column=1, sticky="nsew")
        self.main_content_frame.grid_rowconfigure(0, weight=1) # The row where pages will be stacked
        self.main_content_frame.grid_columnconfigure(0, weight=1) # The column where pages will be stacked
        print("[DEBUG - AppController] Main content frame created and gridded.")

        # Initialize pages and add them to the dictionary
        # Pass db_path, known_faces_dir, and sound_assets_dir to relevant pages
        self.pages = {
            "Home": HomePage(self.main_content_frame, self, self.database_file, self.known_faces_dir, self.sound_assets_dir),
            "AddStudent": AddStudentPage(self.main_content_frame, self, self.database_file, self.known_faces_dir),
            "AccessLog": AccessLogPage(self.main_content_frame, self, self.database_file), # AccessLogPage only needs db_path
            "Settings": SettingsPage(self.main_content_frame, self, self.database_file, self.known_faces_dir, self.sound_assets_dir)
        }
        print("[DEBUG - AppController] All UI pages initialized.")

        # Place all pages in the main_content_frame, but stack them
        # They all occupy grid(row=0, column=0) within main_content_frame
        for page_name, page_instance in self.pages.items():
            # Initially grid all pages, but they will be hidden or covered by show_page
            page_instance.grid(row=0, column=0, sticky="nsew", ipadx=10, ipady=10)
            # Hide them initially, show_page will raise the correct one
            page_instance.grid_forget()
        print("[DEBUG - AppController] All pages initially gridded and then hidden (grid_forget).")


        self.show_page("Home") # Show the Home page by default after login
        print("[DEBUG - AppController] show_page('Home') called.")


    def create_sidebar(self):
        """Creates the navigation sidebar."""
        self.sidebar = ttk.Frame(self, width=150, relief="raised", style="Sidebar.TFrame")
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False) # Prevent sidebar from resizing based on content
        print("[DEBUG - AppController] Sidebar created and gridded.")

        # Apply a custom style to the sidebar
        style = ttk.Style()
        # Set a darker background for the sidebar frame for better contrast with light buttons
        style.configure("Sidebar.TFrame", background="#2C3E50") # Dark Blue/Grey

        # Define button style for improved readability
        style.configure("Sidebar.TButton",
                        background="#ECF0F1",  # Light grey/almost white button background
                        foreground="#2C3E50",  # Dark blue/grey text color (matching sidebar frame)
                        font=("Arial", 12, "bold"), # Increased font size and bold
                        padding=12,            # Increased padding for larger buttons
                        relief="flat"          # Flat relief for a modern look
                       )
        # Define hover (active) state for buttons
        style.map("Sidebar.TButton",
                  background=[('active', '#BDC3C7')], # Slightly darker light grey on hover
                  foreground=[('active', '#1ABC9C')]  # Vibrant green accent color for text on hover
                 )

        # Title/Logo in sidebar - ensure good contrast
        ttk.Label(self.sidebar, text="Admin Panel", font=("Arial", 14, "bold"), background="#2C3E50", foreground="white").pack(pady=(20, 10))
        ttk.Label(self.sidebar, text=f"Logged in as: {self.logged_in_admin.get('username', 'Admin')}", font=("Arial", 10), background="#2C3E50", foreground="lightgray").pack(pady=(0, 20))


        # Navigation Buttons - using the new style
        ttk.Button(self.sidebar, text="Home", command=lambda: self.show_page("Home"), style="Sidebar.TButton").pack(fill="x", padx=10, pady=5)
        ttk.Button(self.sidebar, text="Manage Students", command=lambda: self.show_page("AddStudent"), style="Sidebar.TButton").pack(fill="x", padx=10, pady=5)
        ttk.Button(self.sidebar, text="Access Log", command=lambda: self.show_page("AccessLog"), style="Sidebar.TButton").pack(fill="x", padx=10, pady=5)
        ttk.Button(self.sidebar, text="Settings", command=lambda: self.show_page("Settings"), style="Sidebar.TButton").pack(fill="x", padx=10, pady=5)
        ttk.Button(self.sidebar, text="Logout", command=self.logout, style="Sidebar.TButton").pack(fill="x", padx=10, pady=(20, 5))
        print("[DEBUG - AppController] Sidebar buttons created and packed.")


    def show_page(self, page_name):
        """Shows the specified page and hides others."""
        print(f"[DEBUG - AppController] Attempting to show page: {page_name}")
        if self.current_page and self.current_page != self.pages.get(page_name):
            # Call on_hide method of the current page if it exists
            if hasattr(self.current_page, 'on_hide'):
                print(f"[DEBUG - AppController] Calling on_hide for current page: {self.current_page.__class__.__name__}")
                self.current_page.on_hide()
            self.current_page.grid_forget() # Hide the current page
            print(f"[DEBUG - AppController] Previous page '{self.current_page.__class__.__name__}' hidden.")


        page_to_show = self.pages.get(page_name)
        if page_to_show:
            page_to_show.grid(row=0, column=0, sticky="nsew") # Display the new page
            page_to_show.tkraise() # Bring the page to the front
            self.current_page = page_to_show
            # Call on_show method of the new page if it exists
            if hasattr(self.current_page, 'on_show'):
                print(f"[DEBUG - AppController] Calling on_show for new page: {self.current_page.__class__.__name__}")
                self.current_page.on_show()
            print(f"[DEBUG - AppController] Page '{page_name}' displayed and raised.")
        else:
            print(f"[DEBUG - AppController] Error: Page '{page_name}' not found in self.pages dictionary.")


    def logout(self):
        """Logs out the current admin and returns to the login page."""
        print("[DEBUG - AppController] Logging out admin.")
        self.logged_in_admin = None
        # Destroy current layout
        for widget in self.winfo_children():
            widget.destroy()
        print("[DEBUG - AppController] Main window widgets destroyed for logout.")
        # Re-show the login page
        self.show_login_page(self.database_file) # Pass db_path
        # Stop any active camera recognition on Home page if it was running
        if "Home" in self.pages and hasattr(self.pages["Home"], 'stop_face_recognition'):
             print("[DEBUG - AppController] Stopping Home page recognition after logout.")
             self.pages["Home"].stop_face_recognition()


    def _schedule_daily_refresh(self):
        """
        Schedules a daily refresh task to run shortly after midnight (e.g., 00:01).
        This will clear previous day's 'Access Granted' logs from the database.
        """
        # Cancel any existing job to prevent duplicates
        if self._daily_refresh_job:
            self.after_cancel(self._daily_refresh_job)
            print("[DEBUG - AppController] Cancelled existing daily refresh job.")

        now = datetime.now()
        # Schedule for 1 minute past midnight
        next_midnight = (now + timedelta(days=1)).replace(hour=0, minute=1, second=0, microsecond=0)

        # If current time is already past 00:01 today, schedule for next midnight (+2 days)
        # This handles cases where the app starts up *after* 00:01 on the current day
        # and we want the refresh to target the *next* day, not try to run for 'yesterday'.
        if now.time() >= dt_time(0, 1) and now.date() == next_midnight.date() - timedelta(days=1):
            next_midnight = (now + timedelta(days=2)).replace(hour=0, minute=1, second=0, microsecond=0)

        time_to_wait = (next_midnight - now).total_seconds()
        delay_ms = int(time_to_wait * 1000)

        print(f"[DEBUG - AppController] Scheduling daily log cleanup for {next_midnight.strftime('%Y-%m-%d %H:%M:%S')} (delay: {delay_ms}ms).")
        self._daily_refresh_job = self.after(delay_ms, self._perform_daily_refresh_and_reschedule)


    def _perform_daily_refresh_and_reschedule(self):
        """
        Executes the daily log refresh and then reschedules itself for the next day.
        """
        print("[DEBUG - AppController] Performing daily log cleanup...")
        # Call the database function to delete old granted logs
        deleted_count = refresh_daily_meal_access(self.database_file)
        print(f"[DEBUG - AppController] Daily log cleanup completed. Deleted {deleted_count} entries.")

        # Optionally, force a refresh of the AccessLogPage if it's currently visible
        if self.current_page and self.current_page == self.pages.get("AccessLog"):
            print("[DEBUG - AppController] Refreshing AccessLogPage after daily cleanup.")
            self.pages["AccessLog"].refresh_log() # This will also update counts

        # Reschedule for the next day
        self._schedule_daily_refresh()
        print("[DEBUG - AppController] Daily log cleanup rescheduled for next day.")


    def on_closing(self):
        """
        Handles the main window closing event.
        Ensures camera resources are released and scheduled jobs are cancelled.
        """
        print("[DEBUG - AppController] Main application window closing initiated.")
        if self.winfo_exists(): # Check if main window still exists before proceeding
             # Stop Home page recognition if it's running to release camera
             if "Home" in self.pages and hasattr(self.pages["Home"], 'stop_face_recognition'):
                 print("[DEBUG - AppController] Attempting to stop camera recognition before closing...")
                 self.pages["Home"].stop_face_recognition()
                 time.sleep(0.1) # Small delay

             # Stop Add Student page camera capture if its form window is open
             if "AddStudent" in self.pages and hasattr(self.pages["AddStudent"], 'student_form_window') and \
                self.pages["AddStudent"].student_form_window is not None and self.pages["AddStudent"].student_form_window.winfo_exists():
                 if hasattr(self.pages["AddStudent"], 'stop_camera'):
                      print("[DEBUG - AppController] Stopping AddStudent page camera before closing.")
                      self.pages["AddStudent"].stop_camera()
                      time.sleep(0.1)

             # Stop Access Log page auto-refresh
             if "AccessLog" in self.pages and hasattr(self.pages["AccessLog"], 'stop_auto_refresh'):
                  print("[DEBUG - AppController] Stopping AccessLog page auto-refresh before closing.")
                  self.pages["AccessLog"].stop_auto_refresh()

             # Cancel the scheduled daily refresh job
             if hasattr(self, '_daily_refresh_job') and self._daily_refresh_job:
                  print("[DEBUG - AppController] Cancelling daily refresh job...")
                  self.after_cancel(self._daily_refresh_job)
                  self._daily_refresh_job = None

             print("[DEBUG - AppController] Destroying application window.")
             self.destroy()
        else:
             print("[DEBUG - AppController] Main window no longer exists, skipping on_closing logic.")
