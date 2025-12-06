# ui/login.py
# This module contains the GUI class for the Admin Login page.
# It is refactored to accept the database file path externally.

import tkinter as tk
from tkinter import messagebox

# Import necessary functions from the database module
# We need find_admin_by_username and check_password from db/database.py
# These functions now require the db_path
from db.database import find_admin_by_username, check_password


class AdminLoginPage(tk.Toplevel):
    """
    GUI for the Admin Login page.
    This is a modal window that appears on top of the main application window.
    It now accepts the database file path.
    """
    # Modified __init__ to accept db_path
    def __init__(self, parent, db_path, login_success_callback):
        # tk.Toplevel creates a new top-level window separate from the main window.
        super().__init__(parent)
        self.parent = parent # Store reference to the parent window (the main app controller)
        self.db_path = db_path # Store the database file path
        self.login_success_callback = login_success_callback # Store the callback function
        print(f"[DEBUG - LoginPage] Initializing with DB Path: {self.db_path}") # Debug print


        self.title("Admin Login")
        # transient makes this window appear on top of the parent and minimizes/closes with it.
        self.transient(parent)
        # grab_set prevents interaction with the parent window until this window is closed.
        self.grab_set()

        self.configure(bg="#f0f2f5") # Set background color for the window

        # Title Label
        tk.Label(self, text="Admin Login", font=("Arial", 16, "bold"), bg="#f0f2f5").pack(pady=20)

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

        # Login Button
        tk.Button(self, text="Login", command=self.attempt_login, bg="#3498db", fg="white").pack(pady=10)

        # Optional: Simulate Login Success Button (for testing UI flow)
        # tk.Button(self, text="Simulate Login Success", command=lambda: self.on_login_success({"username": "simulated_admin", "role": "super_admin"}), bg="#2ecc71", fg="white").pack(pady=5)


        # Protocol to handle window closing (e.g., clicking the 'X' button in the title bar)
        # If the login window is closed, we should exit the entire application.
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Bind the Enter key press event to the attempt_login function
        self.bind('<Return>', lambda event=None: self.attempt_login())

        # Center the window on the screen relative to the parent window.
        # update_idletasks forces Tkinter to calculate widget sizes before centering.
        self.update_idletasks()
        self.geometry(f"+{(self.parent.winfo_screenwidth() - self.winfo_reqwidth()) // 2}+{(self.parent.winfo_screenheight() - self.winfo_reqheight()) // 2}")
        self.lift() # Bring window to front of other windows


    def attempt_login(self):
        """
        Attempts to log in the admin by checking credentials against the database,
        passing the db_path.
        """
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()

        if not username or not password:
            messagebox.showwarning("Input Error", "Please enter both username and password.", parent=self)
            return

        # Use the actual find_admin_by_username function from db/database.py
        # Pass the database file path (self.db_path)
        admin_info = find_admin_by_username(self.db_path, username) # Pass db_path

        if admin_info:
            # Use the actual check_password function from db/database.py
            # Pass the stored password hash from admin_info and the provided password
            # check_password itself doesn't need db_path, only the hash/salt
            if check_password(admin_info['password_hash'], password):
                # Login successful
                messagebox.showinfo("Success", "Login successful!", parent=self)
                self.on_login_success(admin_info) # Call the success handler
            else:
                # Incorrect password
                messagebox.showerror("Login Failed", "Incorrect username or password.", parent=self)
        else:
            # Admin not found
            messagebox.showerror("Login Failed", "Incorrect username or password.", parent=self)


    def on_login_success(self, admin_info):
        """
        Handles actions after a successful admin login.
        Calls the callback function provided by the parent controller.
        """
        self.destroy() # Close the login window
        # Call the callback function in the main application controller
        self.login_success_callback(admin_info)


    def on_closing(self):
        """
        Handles the login window closing event.
        Exits the main application if the login window is closed.
        """
        # Destroy the parent window (the main application) to exit the application.
        self.parent.destroy()
