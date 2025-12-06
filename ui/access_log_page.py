# ui/access_log_page.py
# This module contains the GUI class for the Access Log page,
# displaying the history of meal access attempts with color-coding and auto-refresh.
# It is refactored to accept the database file path externally.

import tkinter as tk
from tkinter import ttk # For Treeview widget
from datetime import datetime, timedelta, time as dt_time # For time calculations
import time # For sleep if needed, though after() is preferred
import os # Needed for os.path operations

# Import necessary functions from the database module
# We need load_access_log_from_db for the log data
# We also need the new get_daily_granted_meal_counts
from db.database import load_access_log_from_db, get_daily_granted_meal_counts, refresh_daily_meal_access # Ensure get_daily_granted_meal_counts is imported


# --- Configuration and Paths ---
# Removed base_path calculation. The db_path will be passed to the AccessLogPage instance.

# --- Auto-Refresh Configuration ---
REFRESH_INTERVAL_SECONDS = 15 # How often to refresh the log display in seconds


class AccessLogPage(tk.Frame):
    """
    GUI for the Access Log page.
    Displays a history of meal access attempts with color-coding and auto-refresh.
    It now accepts the database file path externally.
    Only shows "Access Granted" entries and provides daily meal counts.
    """
    # Modified __init__ to accept db_path
    def __init__(self, parent, controller, db_path):
        super().__init__(parent)
        self.controller = controller # Reference to the main application controller
        self.db_path = db_path # Store the database file path
        print(f"[DEBUG - AccessLogPage] Initializing with DB Path: {self.db_path}") # Debug print

        self._auto_refresh_job = None # Variable to hold the scheduled job ID
        self._daily_refresh_check_job = None # New variable for daily cleanup check

        self.create_widgets()
        # Log is refreshed when the page is shown (see on_show method)


    def create_widgets(self):
        """Creates the GUI widgets for the Access Log page."""
        # Configure grid layout for the main frame
        self.grid_columnconfigure(0, weight=1) # Single column for all content
        self.grid_rowconfigure(0, weight=0) # Counts frame row
        self.grid_rowconfigure(1, weight=0) # Search bar row
        self.grid_rowconfigure(2, weight=1) # Treeview row

        # --- Daily Counts Display ---
        counts_frame = ttk.LabelFrame(self, text="Daily Meal Access Summary", padding="10")
        counts_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 5))
        counts_frame.columnconfigure(0, weight=1) # For labels to align left
        counts_frame.columnconfigure(1, weight=1) # For counts to align right
        counts_frame.columnconfigure(2, weight=1) # For labels to align left
        counts_frame.columnconfigure(3, weight=1) # For counts to align right


        ttk.Label(counts_frame, text="Total Granted Today:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.total_granted_label = ttk.Label(counts_frame, text="0", font=("Arial", 12, "bold"))
        self.total_granted_label.grid(row=0, column=1, sticky="e", padx=5, pady=2)

        ttk.Label(counts_frame, text="Breakfast Granted:").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        self.breakfast_granted_label = ttk.Label(counts_frame, text="0")
        self.breakfast_granted_label.grid(row=1, column=1, sticky="e", padx=5, pady=2)

        ttk.Label(counts_frame, text="Lunch Granted:").grid(row=1, column=2, sticky="w", padx=5, pady=2)
        self.lunch_granted_label = ttk.Label(counts_frame, text="0")
        self.lunch_granted_label.grid(row=1, column=3, sticky="e", padx=5, pady=2)

        ttk.Label(counts_frame, text="Dinner Granted:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
        self.dinner_granted_label = ttk.Label(counts_frame, text="0")
        self.dinner_granted_label.grid(row=2, column=1, sticky="e", padx=5, pady=2)


        # --- Search Bar ---
        search_frame = ttk.Frame(self)
        search_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 5))
        search_frame.grid_columnconfigure(0, weight=1) # Entry column
        search_frame.grid_columnconfigure(1, weight=0) # Button column

        self.log_search_entry = ttk.Entry(search_frame, width=50)
        self.log_search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.log_search_entry.bind("<KeyRelease>", self.filter_log) # Bind key release event for filtering

        search_button = ttk.Button(search_frame, text="Search Log", command=lambda: self.filter_log(None)) # Pass None for event
        search_button.grid(row=0, column=1, sticky="e")


        # --- Access Log Treeview (Only Granted Columns) ---
        self.log_tree = ttk.Treeview(self, columns=("Timestamp", "Student ID", "Student Name", "Meal Type"), show="headings")
        self.log_tree.grid(row=2, column=0, sticky="nsew", padx=10, pady=(0, 10)) # Changed row to 2

        # Define column headings (simplified)
        self.log_tree.heading("Timestamp", text="Timestamp")
        self.log_tree.heading("Student ID", text="Student ID")
        self.log_tree.heading("Student Name", text="Student Name")
        self.log_tree.heading("Meal Type", text="Meal Type") # New column for meal type


        # Define column widths (adjust as needed)
        self.log_tree.column("Timestamp", width=180, anchor="center") # Wider for full timestamp
        self.log_tree.column("Student ID", width=100, anchor="center")
        self.log_tree.column("Student Name", width=150, anchor="w")
        self.log_tree.column("Meal Type", width=100, anchor="center")


        # Add a scrollbar to the Treeview
        log_scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.log_tree.yview)
        log_scrollbar.grid(row=2, column=1, sticky="ns", pady=(0, 10)) # Changed row to 2
        self.log_tree.configure(yscrollcommand=log_scrollbar.set)

        # Removed custom Treeview Styles for color-coding as only "Granted" will be shown


    def refresh_log(self, query=None):
        """
        Loads 'Access Granted' log data and daily counts from the database
        and populates the Treeview and count labels.
        """
        print(f"[DEBUG - AccessLogPage] Refreshing access log with query: '{query}' using DB: {self.db_path}") # Debug print
        # Clear existing items in the Treeview
        for item in self.log_tree.get_children():
            self.log_tree.delete(item)

        # Load only 'Access Granted' log entries from the database
        log_entries = load_access_log_from_db(self.db_path, query)

        # Populate the Treeview
        if log_entries:
            print(f"[DEBUG - AccessLogPage] Loaded {len(log_entries)} 'Access Granted' log entries.") # Debug print
            for entry in log_entries:
                # Ensure correct keys are accessed from the dictionary row
                # The expected keys from load_access_log_from_db are:
                # student_id, student_name, timestamp, result, meal_type, reason, performed_by_admin
                # We only need: timestamp, student_id, student_name, meal_type
                timestamp_raw = entry.get('timestamp', 'N/A')
                student_id = entry.get('student_id', 'N/A')
                student_name = entry.get('student_name', 'N/A')
                meal_type = entry.get('meal_type', 'N/A')

                # Format timestamp for display (e.g., "YYYY-MM-DD HH:MM:SS")
                try:
                    dt_obj = datetime.fromisoformat(timestamp_raw)
                    timestamp_display = dt_obj.strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    timestamp_display = timestamp_raw # Use raw if parsing fails

                # Insert data into the treeview.
                # Order of values matches columns: Timestamp, Student ID, Student Name, Meal Type
                self.log_tree.insert("", "end", values=(timestamp_display, student_id, student_name, meal_type))
        else:
            print("[DEBUG - AccessLogPage] No 'Access Granted' log entries found in the database or query returned no results.") # Debug print

        # --- Update Daily Counts ---
        self.update_daily_counts()


    def update_daily_counts(self):
        """Fetches and updates the daily granted meal counts."""
        print("[DEBUG - AccessLogPage] Updating daily meal counts.") # Debug print
        counts = get_daily_granted_meal_counts(self.db_path)
        print(f"[DEBUG - AccessLogPage] Fetched daily counts: {counts}") # Debug print

        self.total_granted_label.config(text=str(counts.get('total', 0)))
        self.breakfast_granted_label.config(text=str(counts.get('Breakfast', 0)))
        self.lunch_granted_label.config(text=str(counts.get('Lunch', 0)))
        self.dinner_granted_label.config(text=str(counts.get('Dinner', 0)))


    def filter_log(self, event):
        """Filters the access log in the Treeview based on the search query."""
        query = self.log_search_entry.get().strip()
        self.refresh_log(query) # Reload log with the filter query


    # --- Auto-Refresh Logic ---

    def start_auto_refresh(self):
        """Starts the periodic auto-refresh of the access log display and daily cleanup check."""
        # Cancel any existing scheduled job first
        self.stop_auto_refresh()
        print(f"[DEBUG - AccessLogPage] Starting auto-refresh for Access Log (interval: {REFRESH_INTERVAL_SECONDS} seconds).") # Debug print
        # Schedule the first refresh after the interval
        self._auto_refresh_job = self.after(REFRESH_INTERVAL_SECONDS * 1000, self.perform_auto_refresh)

        # Schedule the daily cleanup check. This is separate from the app_controller's daily refresh.
        # This ensures the AccessLogPage itself triggers a cleanup check if it's open
        # and somehow missed the app_controller's daily refresh (e.g., if app was closed overnight).
        # It's a safeguard to ensure the counts are always based on the current day.
        self.schedule_daily_cleanup_check()


    def stop_auto_refresh(self):
        """Stops the periodic auto-refresh of the access log display and daily cleanup check."""
        if self._auto_refresh_job is not None:
            print("[DEBUG - AccessLogPage] Stopping auto-refresh for Access Log.") # Debug print
            self.after_cancel(self._auto_refresh_job)
            self._auto_refresh_job = None # Clear the scheduled job ID
        if self._daily_refresh_check_job is not None:
            print("[DEBUG - AccessLogPage] Stopping daily cleanup check for Access Log.") # Debug print
            self.after_cancel(self._daily_refresh_check_job)
            self._daily_refresh_check_job = None


    def perform_auto_refresh(self):
        """Performs the log refresh and schedules the next one."""
        print("[DEBUG - AccessLogPage] Performing auto-refresh...") # Debug print
        # Get the current search query from the entry field
        current_query = None
        # Check if the entry widget exists before trying to get its value
        if hasattr(self, 'log_search_entry') and self.log_search_entry.winfo_exists():
             current_query = self.log_search_entry.get().strip()
             print(f"[DEBUG - AccessLogPage] Auto-refresh using current query: '{current_query}'") # Debug print

        self.refresh_log(current_query) # Refresh log with current search query and update counts

        # Schedule the next auto-refresh only if the page is still visible
        # Check if the widget (page) still exists before scheduling the next job
        if self.winfo_exists():
            # print("[DEBUG - AccessLogPage] Scheduling next auto-refresh.") # Debug print
            self.start_auto_refresh() # Schedule the *next* refresh
        else:
            print("[DEBUG - AccessLogPage] Access Log page is no longer visible, auto-refresh stopped.") # Debug print
            self.stop_auto_refresh() # Ensure job is cancelled if widget is gone


    def schedule_daily_cleanup_check(self):
        """
        Schedules a check to run at midnight (or shortly after) to trigger the
        daily log refresh if it hasn't already happened for the day.
        This is a failsafe for the AccessLogPage itself.
        """
        # Cancel any existing check job
        if self._daily_refresh_check_job:
            self.after_cancel(self._daily_refresh_check_job)

        now = datetime.now()
        # Schedule for 1 minute past midnight
        next_midnight = (now + timedelta(days=1)).replace(hour=0, minute=1, second=0, microsecond=0)
        
        time_to_wait = (next_midnight - now).total_seconds()
        
        # If the target time is in the past (e.g., if app started just after midnight),
        # schedule for next midnight. Or, if it's already past 00:01 today, schedule for next day.
        if time_to_wait < 0:
            next_midnight = (now + timedelta(days=2)).replace(hour=0, minute=1, second=0, microsecond=0)
            time_to_wait = (next_midnight - now).total_seconds()


        delay_ms = int(time_to_wait * 1000)
        print(f"[DEBUG - AccessLogPage] Scheduling daily cleanup check for {next_midnight.strftime('%Y-%m-%d %H:%M:%S')} (delay: {delay_ms}ms).")
        self._daily_refresh_check_job = self.after(delay_ms, self._trigger_daily_cleanup_and_reschedule)


    def _trigger_daily_cleanup_and_reschedule(self):
        """
        Triggers the daily cleanup if needed and reschedules the next check.
        """
        print("[DEBUG - AccessLogPage] Executing daily cleanup check...")
        # Call the database function to perform the actual cleanup
        # This function only deletes entries older than today, so it's safe to call.
        deleted_count = refresh_daily_meal_access(self.db_path)
        if deleted_count > 0:
            print(f"[DEBUG - AccessLogPage] Daily cleanup removed {deleted_count} old entries.")
            self.refresh_log() # Refresh display to show cleared logs and updated counts

        # Reschedule for the next day
        self.schedule_daily_cleanup_check()
        print("[DEBUG - AccessLogPage] Daily cleanup check rescheduled.")


    # --- Page Lifecycle Methods ---
    # These methods are called by the controller when switching pages

    def on_show(self):
        """Called when the page is shown."""
        print("[DEBUG - AccessLogPage] AccessLogPage shown.") # Debug print
        self.refresh_log() # Initial refresh when shown (includes counts)
        self.start_auto_refresh() # Start the periodic auto-refresh and daily cleanup check

    def on_hide(self):
        """Called when the page is hidden."""
        print("[DEBUG - AccessLogPage] AccessLogPage hidden.") # Debug print
        self.stop_auto_refresh() # Stop auto-refresh and daily cleanup check when the page is hidden
