# main.py
# This is the main entry point for the Face Recognizer application.
# It initializes and runs the main application window.

import sys
import os

# Add the project root directory to the Python path
# This allows importing modules from ui/, db/, logic/, utils/ directly
# when running main.py from the project root.
# This is a common practice for simple projects, but for larger projects,
# consider more robust package management.
project_root = os.path.dirname(os.path.abspath(__file__))
if project_root not in sys.path:
    sys.path.append(project_root)

# Import the main application class from app_controller
from app_controller import StudentMealApp

# Note: Database initialization is now handled within the StudentMealApp class
# in app_controller.py when the app is initialized.

if __name__ == "__main__":
    # Create an instance of the main application window
    app = StudentMealApp()

    # Start the Tkinter event loop
    # This keeps the application running and responsive to user interactions
    app.mainloop()
