# ui/admin_setup.py
# This module contains the GUI class for setting up the first admin account.
# It is refactored to accept the database file path externally.

import tkinter as tk
from tkinter import messagebox

# Import necessary functions from the database module
# We need admin_exists and add_admin from db/database.py
# These functions now require the db_path
from db.database import admin_exists, add_admin


class InitialAdminSetupPage(tk.Toplevel):
    """
    GUI for setting up the first admin account when no admins are found in the database.
    This is a modal window that appears on top of the main application window.
    It now accepts the database file path.
    """
    # Modified __init__ to accept db_path
    def __init__(self, parent, db_path):
        # tk.Toplevel creates a new top-level window separate from the main window.
        super().__init__(parent)
        self.parent = parent # Store reference to the parent window (the main app controller)
        self.db_path = db_path # Store the database file path
        print(f"[DEBUG - AdminSetupPage] Initializing with DB Path: {self.db_path}") # Debug print

        self.title("Setup First Admin Account")
        # transient makes this window appear on top of the parent and minimizes/closes with it.
        self.transient(parent)
        # grab_set prevents interaction with the parent window until this window is closed.
        self.grab_set()

        self.configure(bg="#f0f2f5") # Set background color for the window

        # Title Label
        tk.Label(self, text="Setup First Admin Account", font=("Arial", 16, "bold"), bg="#f0f2f5").pack(pady=20)
        # Informational label
        tk.Label(self, text="No admin accounts found. Create the first admin.", bg="#f0f2f5").pack(pady=5)

        # Username Input Field
        self.username_label = tk.Label(self, text="Username:", bg="#f0f2f5")
        self.username_label.pack()
        self.username_entry = tk.Entry(self, width=30)
        self.username_entry.pack(pady=5)

        # Password Input Field
        self.password_label = tk.Label(self, text="Password:", bg="#f0f2f5")
        self.password_label.pack()
        self.password_entry = tk.Entry(self, show="*", width=30) # show="*" hides input characters
        self.password_entry.pack(pady=5)

        # Confirm Password Input Field
        self.confirm_password_label = tk.Label(self, text="Confirm Password:", bg="#f0f2f5")
        self.confirm_password_label.pack()
        self.confirm_password_entry = tk.Entry(self, show="*", width=30) # show="*" hides input characters
        self.confirm_password_entry.pack(pady=5)

        # Create Admin Button
        tk.Button(self, text="Create Admin", command=self.create_first_admin, bg="#27ae60", fg="white").pack(pady=10)

        # Protocol to handle window closing (e.g., clicking the 'X' button in the title bar)
        # If the setup window is closed, we should exit the entire application.
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Bind the Enter key press event to the create_first_admin function
        self.bind('<Return>', lambda event=None: self.create_first_admin())

        # Center the window on the screen relative to the parent window.
        # update_idletasks forces Tkinter to calculate widget sizes before centering.
        self.update_idletasks()
        self.geometry(f"+{(self.parent.winfo_screenwidth() - self.winfo_reqwidth()) // 2}+{(self.parent.winfo_screenheight() - self.winfo_reqheight()) // 2}")
        self.lift() # Bring window to front of other windows


    def create_first_admin(self):
        """
        Handles the logic for creating the first admin account.
        Validates input and calls the add_admin function, passing the db_path.
        """
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        confirm_password = self.confirm_password_entry.get().strip()

        # Input validation checks
        if not username or not password or not confirm_password:
            messagebox.showwarning("Input Error", "Please fill in all fields.", parent=self)
            return # Stop if any field is empty

        if password != confirm_password:
            messagebox.showwarning("Input Error", "Passwords do not match.", parent=self)
            return # Stop if passwords don't match

        # Call the add_admin function from the database module to create the admin.
        # Pass the database file path (self.db_path)
        if add_admin(self.db_path, username, password, role='super_admin'): # Pass db_path
            messagebox.showinfo("Success", "First admin account created successfully! Please log in now.", parent=self)
            self.destroy() # Close the setup window after success
            # Call a method on the parent (main app controller) to show the login page next.
            # Pass the database path to show_login_page
            self.parent.show_login_page(self.db_path) # Pass db_path
        else:
             # This error case might occur if, for example, the username already exists
             # (though less likely for the *first* admin unless there's a race condition or prior data).
             messagebox.showerror("Error", "Could not create admin account. It might already exist?", parent=self)

    def on_closing(self):
        """
        Handles the login window closing event.
        Exits the main application if the setup window is closed.
        """
        # Destroy the parent window (the main application) to exit the application.
        self.parent.destroy()
