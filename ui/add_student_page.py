# ui/add_student_page.py
# This module contains the GUI class for the Add Student page,
# managing student information, face capture, and student data.
# It is refactored to accept data paths externally and remove the separate image directory listing.

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import os
import cv2 # For webcam access and image processing
import face_recognition # For face detection during capture
from datetime import datetime
import sys
import numpy as np
from PIL import Image, ImageTk # For handling images in Tkinter
import threading # For running camera processing in a separate thread
import time # For timestamps
import re # For input validation and parsing
import shutil # Re-added for potential copy/paste of directories later, but primarily for deletion safety
import json # For handling metadata during copy/paste

# Import necessary functions from other modules
# We need database functions for student data management
# These functions now require the db_path
from db.database import (
    save_student_to_db, delete_student_from_db, load_students_from_db,
    get_student_name_from_db # Might be needed if showing name during capture/edit
)
# We need face capture logic functions
# These functions now require the known_faces_dir
from logic.face_capture import process_capture_frames, manual_capture, stop_capture_thread
# We need face recognition loading functions to trigger reload after adding/deleting
# This function now requires known_faces_dir and db_path
from logic.face_recognition import load_known_faces, save_known_faces_to_pickle_cache


# --- Configuration and Paths ---
# Removed base_path and KNOWN_FACES_DIR calculation.
# These paths will be passed to the AddStudentPage instance.

# Define allowed characters for Student ID (basic alphanumeric and hyphen/underscore)
# This helps prevent issues with file paths
ALLOWED_ID_CHARS = re.compile(r'^[a-zA-Z0-9_-]+$')

class AddStudentPage(tk.Frame):
    """
    GUI for the Add Student page.
    Allows adding, editing, deleting students, capturing face images,
    and managing student data.
    It now accepts data paths externally and integrates image management
    more directly with student records.
    """
    # Modified __init__ to accept db_path and known_faces_dir
    def __init__(self, parent, controller, db_path, known_faces_dir):
        super().__init__(parent)
        self.controller = controller # Reference to the main application controller
        self.db_path = db_path # Store the database file path
        self.known_faces_dir = known_faces_dir # Store the known faces directory path
        print(f"[DEBUG - AddStudentPage] Initializing with DB Path: {self.db_path}, Known Faces Dir: {self.known_faces_dir}") # Debug print


        self.cap = None # Webcam capture object
        self.stop_capture_event = threading.Event() # Event to signal capture thread to stop
        self.capture_thread = None # Thread for camera feed processing
        self.current_student_id = None # Store the ID of the student being captured/edited
        self.student_form_window = None # Reference to the capture Toplevel window (renamed for clarity)
        self.image_viewer_window = None # Reference to the image viewer Toplevel window (New)

        self.create_widgets()
        self.load_students() # Load students when the page is initialized


    def create_widgets(self):
        """Creates the GUI widgets for the Add Student page."""
        # Configure grid layout for the main frame - Now only one main column
        self.grid_columnconfigure(0, weight=1) # Main content column
        self.grid_rowconfigure(0, weight=1) # Main content row


        # --- Main Content Frame: Student List and Details ---
        main_frame = ttk.Frame(self)
        main_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        main_frame.grid_columnconfigure(0, weight=1)
        main_frame.grid_rowconfigure(1, weight=0) # Search frame row
        main_frame.grid_rowconfigure(2, weight=0) # Sort frame row (NEW)
        main_frame.grid_rowconfigure(3, weight=1) # Treeview row
        main_frame.grid_rowconfigure(4, weight=0) # Count label row
        main_frame.grid_rowconfigure(5, weight=0) # Buttons row


        # Student Search Bar
        search_frame = ttk.Frame(main_frame)
        search_frame.grid(row=1, column=0, sticky="ew", pady=(0, 5)) # Changed row to 1
        search_frame.grid_columnconfigure(0, weight=1)

        self.student_search_entry = ttk.Entry(search_frame, width=40)
        self.student_search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.student_search_entry.bind("<KeyRelease>", self.filter_students) # Bind key release event for filtering

        self.student_search_button = ttk.Button(search_frame, text="Search", command=lambda: self.filter_students(None)) # Pass None for event
        self.student_search_button.grid(row=0, column=1, sticky="e")

        # --- Sort Options (NEW) ---
        sort_options_frame = ttk.Frame(main_frame)
        sort_options_frame.grid(row=2, column=0, sticky="ew", pady=(5, 5)) # Placed at row 2
        sort_options_frame.grid_columnconfigure(1, weight=1) # Make combobox expand

        ttk.Label(sort_options_frame, text="Sort By:").grid(row=0, column=0, sticky="w", padx=(0, 5))
        self.sort_by_combobox = ttk.Combobox(sort_options_frame,
                                            values=["Student ID", "Name", "Department (then Year)"],
                                            state="readonly")
        self.sort_by_combobox.grid(row=0, column=1, sticky="ew", padx=(0, 5))
        self.sort_by_combobox.set("Student ID") # Default sort
        self.sort_by_combobox.bind("<<ComboboxSelected>>", self.apply_sorting)
        # --- End Sort Options ---


        # Student List (Treeview)
        # Added a new column for the number
        # Changed selectmode to tk.EXTENDED to allow multi-selection
        self.student_tree = ttk.Treeview(main_frame, columns=("Number", "ID", "Name", "Department"), show="headings", selectmode="extended")
        self.student_tree.grid(row=3, column=0, sticky="nsew") # Changed row to 3

        # Define column headings
        self.student_tree.heading("Number", text="#") # Heading for the number column
        self.student_tree.heading("ID", text="Student ID")
        self.student_tree.heading("Name", text="Name")
        self.student_tree.heading("Department", text="Department")

        # Define column widths (adjust as needed)
        self.student_tree.column("Number", width=40, anchor="center") # Width for the number column
        self.student_tree.column("ID", width=100, anchor="center")
        self.student_tree.column("Name", width=150, anchor="w")
        self.student_tree.column("Department", width=150, anchor="w")

        # Add a scrollbar to the Treeview
        student_scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=self.student_tree.yview)
        student_scrollbar.grid(row=3, column=1, sticky="ns") # Changed row to 3
        self.student_tree.configure(yscrollcommand=student_scrollbar.set)

        # Bind double-click event to Treeview items for editing
        self.student_tree.bind("<Double-1>", self.on_student_double_click)

        # Student Count Label (New)
        self.student_count_label = ttk.Label(main_frame, text="Total Students: 0")
        self.student_count_label.grid(row=4, column=0, sticky="w", pady=(5, 0)) # Changed row to 4


        # Student Management Buttons
        student_buttons_frame = ttk.Frame(main_frame)
        student_buttons_frame.grid(row=5, column=0, sticky="ew", pady=(5, 0)) # Changed row to 5
        student_buttons_frame.grid_columnconfigure(0, weight=1)
        student_buttons_frame.grid_columnconfigure(1, weight=1)
        student_buttons_frame.grid_columnconfigure(2, weight=1)
        student_buttons_frame.grid_columnconfigure(3, weight=1) # For Select All/None
        student_buttons_frame.grid_columnconfigure(4, weight=1) # For Copy/Paste

        self.add_student_button = ttk.Button(student_buttons_frame, text="Add New Student", command=self.open_add_student_window)
        self.add_student_button.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.edit_student_button = ttk.Button(student_buttons_frame, text="Edit Selected Student", command=self.open_edit_student_window)
        self.edit_student_button.grid(row=0, column=1, sticky="ew", padx=5)
        self.edit_student_button.config(state="disabled") # Disable initially

        self.delete_student_button = ttk.Button(student_buttons_frame, text="Delete Selected Student(s)", command=self.delete_selected_student)
        self.delete_student_button.grid(row=0, column=2, sticky="ew", padx=(5, 0))
        self.delete_student_button.config(state="disabled") # Disable initially

        self.select_all_button = ttk.Button(student_buttons_frame, text="Select All", command=self.select_all_students)
        self.select_all_button.grid(row=1, column=0, sticky="ew", padx=(0, 5), pady=5)

        self.deselect_all_button = ttk.Button(student_buttons_frame, text="Deselect All", command=self.deselect_all_students)
        self.deselect_all_button.grid(row=1, column=1, sticky="ew", padx=5, pady=5)

        self.copy_selected_button = ttk.Button(student_buttons_frame, text="Copy Selected Student(s)", command=self.copy_selected_students)
        self.copy_selected_button.grid(row=1, column=2, sticky="ew", padx=5, pady=5)
        self.copy_selected_button.config(state="disabled") # Disable initially

        self.paste_students_button = ttk.Button(student_buttons_frame, text="Paste Students from Folder", command=self.paste_students_from_folder)
        self.paste_students_button.grid(row=1, column=3, sticky="ew", padx=(5, 0), pady=5)

        # Bind selection event to enable/disable edit/delete/copy buttons
        self.student_tree.bind("<<TreeviewSelect>>", self.on_student_select)


        # Removed the entire right_frame for image directory listing


    def load_students(self, query=None):
        """Loads student data from the database and prepares it for display."""
        print(f"[DEBUG - AddStudentPage] Attempting to load students with query: '{query}' using DB: {self.db_path}") # Debug print
        # Load students from the database - Pass the db_path
        students_data = load_students_from_db(self.db_path, query)
        self.display_students_in_treeview(students_data) # Pass to new display method


    def display_students_in_treeview(self, students_data):
        """
        Populates and sorts the Treeview with student data based on current sort settings.
        """
        # Clear existing items in the Treeview
        for item in self.student_tree.get_children():
            self.student_tree.delete(item)

        if not students_data:
            print("[DEBUG - AddStudentPage] No students found or filtered, Treeview cleared.")
            self.student_count_label.config(text="Total Students: 0")
            return

        # Convert dictionary to list of tuples for sorting
        # Each tuple: (student_id, name, department)
        students_list = []
        for student_id, data in students_data.items():
            students_list.append({
                'id': student_id,
                'name': data['name'],
                'department': data['department']
            })

        # Apply sorting
        sort_option = self.sort_by_combobox.get()
        if sort_option == "Student ID":
            students_list.sort(key=lambda x: x['id'].lower())
            print("[DEBUG - AddStudentPage] Sorted by Student ID.")
        elif sort_option == "Name":
            students_list.sort(key=lambda x: x['name'].lower())
            print("[DEBUG - AddStudentPage] Sorted by Name.")
        elif sort_option == "Department (then Year)":
            # Primary sort by department, secondary sort by extracted year
            students_list.sort(key=lambda x: (x['department'].lower(), self._extract_year_from_department(x['department'])))
            print("[DEBUG - AddStudentPage] Sorted by Department (then Year).")
        # Default is implicitly by Student ID if none match or initially
        else:
            students_list.sort(key=lambda x: x['id'].lower())
            print("[DEBUG - AddStudentPage] Default sort by Student ID.")


        # Populate the Treeview with numbering
        for i, student in enumerate(students_list):
            self.student_tree.insert("", "end", values=(i + 1, student['id'], student['name'], student['department']))

        print(f"[DEBUG - AddStudentPage] Displayed {len(students_list)} students in Treeview.")
        # Update the total count label
        self.student_count_label.config(text=f"Total Students: {len(students_list)}")


    def _extract_year_from_department(self, department_string):
        """
        Attempts to extract a numerical year from a department string.
        Returns the year as an int, or a high number (e.g., 999) if no year is found
        so non-year departments sort last.
        Example: "Computer Science - 3rd Year" -> 3
        """
        # Regex to find numbers followed by "st", "nd", "rd", "th" and "Year" (case-insensitive)
        match = re.search(r'(\d+)(?:st|nd|rd|th)?\s*Year', department_string, re.IGNORECASE)
        if match:
            return int(match.group(1))
        # If no explicit year like "3rd Year" is found, assign a value that places it
        # logically (e.g., at the end of departments with years)
        return 999 # Assign a high value to sort non-year departments after year-specific ones


    def apply_sorting(self, event=None):
        """
        Applies the selected sorting option to the student list.
        Called when the sort combobox selection changes.
        """
        print("[DEBUG - AddStudentPage] Applying sorting...")
        # Get the current search query to re-apply filter with sorting
        current_query = self.student_search_entry.get().strip()
        self.load_students(current_query) # Reload and re-display with current query and new sort order


    def filter_students(self, event):
        """Filters the student list in the Treeview based on the search query."""
        query = self.student_search_entry.get().strip()
        self.load_students(query) # Reload students with the filter query and current sorting


    def on_student_select(self, event):
        """Enables/disables edit/delete buttons based on Treeview selection."""
        selected_items = self.student_tree.selection()
        if selected_items:
            self.delete_student_button.config(state="normal")
            self.copy_selected_button.config(state="normal")
            # Only enable edit if exactly one item is selected
            if len(selected_items) == 1:
                self.edit_student_button.config(state="normal")
            else:
                self.edit_student_button.config(state="disabled")
        else:
            self.edit_student_button.config(state="disabled")
            self.delete_student_button.config(state="disabled")
            self.copy_selected_button.config(state="disabled")


    def on_student_double_click(self, event):
        """Handles double-click on a student row to open the edit window or image viewer."""
        selected_items = self.student_tree.selection()
        if selected_items:
            item = selected_items[0]
            student_id = self.student_tree.item(item, "values")[1] # Get the ID from the second column
            print(f"[DEBUG - AddStudentPage] Double-clicked student ID: {student_id}. Opening image viewer.")
            self.view_student_images(student_id) # Now double-click opens image viewer
        else:
            print("[DEBUG - AddStudentPage] Double-click failed: No student selected.")


    # --- Select All / Deselect All ---
    def select_all_students(self):
        """Selects all students in the Treeview."""
        for item in self.student_tree.get_children():
            self.student_tree.selection_add(item)
        self.on_student_select(None) # Manually trigger select handler to update button states
        print("[DEBUG - AddStudentPage] All students selected.")

    def deselect_all_students(self):
        """Deselects all students in the Treeview."""
        self.student_tree.selection_remove(self.student_tree.selection())
        self.on_student_select(None) # Manually trigger select handler to update button states
        print("[DEBUG - AddStudentPage] All students deselected.")


    # --- Copy/Paste Student Data ---
    def copy_selected_students(self):
        """Copies selected student data (including images) to a temporary, shareable folder."""
        selected_items = self.student_tree.selection()
        if not selected_items:
            messagebox.showwarning("No Selection", "Please select at least one student to copy.", parent=self)
            return

        # Create a temporary directory for the copied data
        copy_temp_dir = filedialog.askdirectory(
            parent=self,
            title="Select Folder to Copy Student Data To"
        )
        if not copy_temp_dir:
            print("[DEBUG - AddStudentPage] Copy operation cancelled by user.")
            return

        students_copied_count = 0
        failed_copies = []

        for item in selected_items:
            student_id = self.student_tree.item(item, "values")[1] # Get ID from Treeview
            student_name = self.student_tree.item(item, "values")[2] # Get Name from Treeview

            # Get student data from DB to ensure we have the correct face_image_dir
            student_data_from_db = load_students_from_db(self.db_path, student_id)
            if not student_data_from_db or student_id not in student_data_from_db:
                failed_copies.append(f"{student_id} (not found in DB)")
                print(f"[DEBUG - AddStudentPage] Failed to copy student {student_id}: Not found in database.")
                continue

            face_image_dir_relative = student_data_from_db[student_id].get('face_image_dir')
            if not face_image_dir_relative:
                failed_copies.append(f"{student_id} (no image directory specified in DB)")
                print(f"[DEBUG - AddStudentPage] Failed to copy student {student_id}: No image directory specified.")
                continue

            # Absolute path to the source student's image directory
            source_student_dir = os.path.join(self.known_faces_dir, face_image_dir_relative)
            # Destination path in the temporary copy directory
            destination_student_dir = os.path.join(copy_temp_dir, student_id)

            # Create a simple JSON file for student metadata
            student_metadata = {
                "student_id": student_id,
                "name": student_name,
                "department": student_data_from_db[student_id]['department']
            }
            metadata_file_path = os.path.join(destination_student_dir, f"{student_id}_metadata.json")

            try:
                # Create the destination directory first
                os.makedirs(destination_student_dir, exist_ok=True)

                # Copy image directory if it exists
                if os.path.exists(source_student_dir) and os.path.isdir(source_student_dir):
                    # Use copytree, but handle if destination exists (important for retries)
                    for item_in_src_dir in os.listdir(source_student_dir):
                        src_item_path = os.path.join(source_student_dir, item_in_src_dir)
                        dst_item_path = os.path.join(destination_student_dir, item_in_src_dir)
                        if os.path.isfile(src_item_path):
                            shutil.copy2(src_item_path, dst_item_path)
                            print(f"[DEBUG - AddStudentPage] Copied image: {src_item_path} to {dst_item_path}")
                else:
                    print(f"[DEBUG - AddStudentPage] No image directory found for {student_id} at {source_student_dir}. Copying metadata only.")

                # Save metadata to JSON
                with open(metadata_file_path, 'w') as f:
                    json.dump(student_metadata, f, indent=4)
                print(f"[DEBUG - AddStudentPage] Saved metadata for {student_id} to {metadata_file_path}")

                students_copied_count += 1

            except Exception as e:
                failed_copies.append(f"{student_id} (Error: {e})")
                print(f"[DEBUG - AddStudentPage] Error copying student {student_id}: {e}")
                # Clean up partially copied directory if an error occurred
                if os.path.exists(destination_student_dir):
                    shutil.rmtree(destination_student_dir)


        if students_copied_count > 0:
            success_message = f"Successfully copied {students_copied_count} student(s) to '{copy_temp_dir}'."
            if failed_copies:
                success_message += "\n\nFailed to copy:" + "\n".join(failed_copies)
                messagebox.showwarning("Copy Complete (with issues)", success_message, parent=self)
            else:
                messagebox.showinfo("Copy Complete", success_message, parent=self)
            print(f"[DEBUG - AddStudentPage] Copy operation summary: {success_message}")
        else:
            messagebox.showerror("Copy Failed", "No students were copied. See console for details.", parent=self)
            print("[DEBUG - AddStudentPage] No students were copied.")


    def paste_students_from_folder(self):
        """Pastes student data (including images) from a selected folder into the application."""
        source_folder = filedialog.askdirectory(
            parent=self,
            title="Select Folder Containing Student Data to Paste"
        )
        if not source_folder:
            print("[DEBUG - AddStudentPage] Paste operation cancelled by user.")
            return

        pasted_students_count = 0
        failed_pastes = []

        # Iterate through subdirectories in the selected source folder
        for item_name in os.listdir(source_folder):
            item_path = os.path.join(source_folder, item_name)

            if os.path.isdir(item_path):
                # Assume each subdirectory represents a student
                student_id = item_name
                metadata_file_path = os.path.join(item_path, f"{student_id}_metadata.json")

                student_metadata = None
                if os.path.exists(metadata_file_path):
                    try:
                        with open(metadata_file_path, 'r') as f:
                            student_metadata = json.load(f)
                            # Basic validation: ensure essential keys exist
                            if not all(k in student_metadata for k in ["student_id", "name", "department"]):
                                raise ValueError("Missing required metadata fields.")
                            if student_metadata["student_id"] != student_id:
                                raise ValueError("Student ID in metadata does not match folder name.")
                    except Exception as e:
                        failed_pastes.append(f"{student_id} (Invalid or missing metadata: {e})")
                        print(f"[DEBUG - AddStudentPage] Skipping paste for {student_id}: Invalid metadata file at {metadata_file_path}. Error: {e}")
                        continue
                else:
                    failed_pastes.append(f"{student_id} (Missing metadata.json)")
                    print(f"[DEBUG - AddStudentPage] Skipping paste for {student_id}: Missing metadata.json at {metadata_file_path}")
                    continue

                name = student_metadata['name']
                department = student_metadata['department']

                # Check if student already exists in the database
                existing_student = load_students_from_db(self.db_path, student_id)
                if existing_student and student_id in existing_student:
                    # If student exists, ask user if they want to overwrite
                    overwrite = messagebox.askyesno(
                        "Student Exists",
                        f"Student ID '{student_id}' already exists. Do you want to overwrite their data and images?",
                        parent=self
                    )
                    if not overwrite:
                        failed_pastes.append(f"{student_id} (Skipped - already exists)")
                        print(f"[DEBUG - AddStudentPage] Skipping paste for {student_id}: Already exists, user chose not to overwrite.")
                        continue
                    else:
                        print(f"[DEBUG - AddStudentPage] Overwriting existing student {student_id}.")

                try:
                    # Copy image files from source subfolder to target known_faces_dir/student_id
                    destination_student_image_dir = os.path.join(self.known_faces_dir, student_id)

                    # Ensure target directory is clean before copying if overwriting
                    if os.path.exists(destination_student_image_dir):
                        print(f"[DEBUG - AddStudentPage] Clearing existing image directory for overwrite: {destination_student_image_dir}")
                        shutil.rmtree(destination_student_image_dir)
                    os.makedirs(destination_student_image_dir, exist_ok=True)

                    copied_images = 0
                    for img_file in os.listdir(item_path):
                        if img_file.lower().endswith(('.jpg', '.png', '.jpeg')):
                            src_img_path = os.path.join(item_path, img_file)
                            dst_img_path = os.path.join(destination_student_image_dir, img_file)
                            shutil.copy2(src_img_path, dst_img_path)
                            copied_images += 1
                            print(f"[DEBUG - AddStudentPage] Copied image: {src_img_path} to {dst_img_path}")

                    if copied_images == 0:
                        print(f"[DEBUG - AddStudentPage] Warning: No images found to copy for student {student_id} from {item_path}.")
                        # Optionally, ask if user wants to proceed without images for this student
                        proceed_without_images = messagebox.askyesno(
                            "No Images Found",
                            f"No face images found for student '{student_id}' in the source folder. Do you want to paste student data without images?",
                            parent=self
                        )
                        if not proceed_without_images:
                            failed_pastes.append(f"{student_id} (Skipped - no images, user cancelled)")
                            print(f"[DEBUG - AddStudentPage] Paste cancelled for {student_id}: No images found, user chose not to proceed.")
                            # Clean up the created empty directory
                            if os.path.exists(destination_student_image_dir):
                                shutil.rmtree(destination_student_image_dir)
                            continue

                    # Save/update student in DB
                    if save_student_to_db(self.db_path, student_id, name, department, self.known_faces_dir):
                        pasted_students_count += 1
                        print(f"[DEBUG - AddStudentPage] Student {student_id} pasted and saved to DB.")
                    else:
                        failed_pastes.append(f"{student_id} (DB save failed)")
                        print(f"[DEBUG - AddStudentPage] Failed to save student {student_id} to DB during paste operation.")
                        # Clean up images if DB save failed
                        if os.path.exists(destination_student_image_dir):
                            shutil.rmtree(destination_student_image_dir)

                except Exception as e:
                    failed_pastes.append(f"{student_id} (Error pasting: {e})")
                    print(f"[DEBUG - AddStudentPage] Error pasting student {student_id}: {e}")
                    # Clean up partially pasted directory if an error occurred
                    if os.path.exists(destination_student_image_dir):
                        shutil.rmtree(destination_student_image_dir)

        if pasted_students_count > 0:
            success_message = f"Successfully pasted {pasted_students_count} student(s)."
            if failed_pastes:
                success_message += "\n\nFailed to paste:" + "\n".join(failed_pastes)
                messagebox.showwarning("Paste Complete (with issues)", success_message, parent=self)
            else:
                messagebox.showinfo("Paste Complete", success_message, parent=self)
            print(f"[DEBUG - AddStudentPage] Paste operation summary: {success_message}")
            self.load_students() # Refresh the list
            # Reload known faces after pasting students
            if "Home" in self.controller.pages and hasattr(self.controller.pages["Home"], 'load_known_faces_instance'):
                 print("[DEBUG - AddStudentPage] Scheduling known faces reload after paste.")
                 self.controller.after(200, self.controller.pages["Home"].load_known_faces_instance)
        else:
            messagebox.showerror("Paste Failed", "No students were pasted. See console for details.", parent=self)
            print("[DEBUG - AddStudentPage] No students were pasted.")


    # --- Add/Edit Student Window ---

    def open_add_student_window(self):
        """Opens a new Toplevel window to add a new student."""
        print("[DEBUG - AddStudentPage] Opening add student window...") # Debug print
        # --- Explicitly reset current_student_id to None for a new student ---
        self.current_student_id = None
        print(f"[DEBUG - AddStudentPage] Resetting self.current_student_id to {self.current_student_id} for new student.") # Debug print
        # --------------------------------------------------------------------
        self.open_student_form_window() # Call the generic form window function

    def open_edit_student_window(self, student_id=None):
        """Opens a new Toplevel window to edit an existing student."""
        print(f"[DEBUG - AddStudentPage] Opening edit student window for ID: {student_id if student_id is not None else 'None'}...") # Debug print
        if student_id is None:
            # Get student ID from selected item if not passed directly (e.g., from button click)
            selected_items = self.student_tree.selection()
            if selected_items and len(selected_items) == 1: # Ensure only one student is selected for edit
                # Get the student ID from the selected row (second column, index 1)
                item = selected_items[0]
                student_id = self.student_tree.item(item, "values")[1] # Get the ID from the second column
            else:
                messagebox.showwarning("Selection Error", "Please select exactly one student to edit.", parent=self)
                print("[DEBUG - AddStudentPage] Edit failed: Zero or multiple students selected.") # Debug print
                return

        # When editing, set current_student_id to the selected student's ID
        self.current_student_id = student_id # Set it here for editing
        print(f"[DEBUG - AddStudentPage] Setting self.current_student_id to {self.current_student_id} for editing.") # Debug print
        self.open_student_form_window(student_id) # Call the generic form window function with student ID


    def open_student_form_window(self, student_id=None):
        """
        Displays a Toplevel window for adding or editing student information
        and capturing face data.
        """
        print(f"[DEBUG - AddStudentPage] Opening student form window for student ID: {student_id if student_id is not None else 'None (Adding)'}...") # Debug print
        # Close any existing form window to prevent multiple windows
        if self.student_form_window and self.student_form_window.winfo_exists():
            print("[DEBUG - AddStudentPage] Student form window already open, bringing to front.") # Debug print
            self.stop_camera() # Ensure camera is stopped if form is reopened
            self.student_form_window.destroy()
            self.student_form_window = None

        self.student_form_window = tk.Toplevel(self.controller)
        self.student_form_window.title("Add/Edit Student")
        self.student_form_window.transient(self.controller) # Make it transient to the main app window
        self.student_form_window.grab_set() # Make it modal
        self.student_form_window.resizable(False, False)
        self.student_form_window.title("Edit Student" if student_id else "Add New Student")
        self.student_form_window.geometry("400x600") # Set a reasonable initial size


        # --- Form Layout ---
        form_frame = ttk.Frame(self.student_form_window, padding="15")
        form_frame.pack(fill="both", expand=True)

        # Student ID
        ttk.Label(form_frame, text="Student ID:").pack(pady=(0, 2))
        self.form_student_id_entry = ttk.Entry(form_frame, width=40)
        self.form_student_id_entry.pack(pady=(0, 10))
        # Disable ID entry if editing existing student
        if student_id:
            self.form_student_id_entry.insert(0, student_id)
            self.form_student_id_entry.config(state="disabled")
        print("[DEBUG - AddStudentPage] Student ID widgets created and packed.") # Debug print


        # Name
        ttk.Label(form_frame, text="Name:").pack(pady=(0, 2))
        self.form_name_entry = ttk.Entry(form_frame, width=40)
        self.form_name_entry.pack(pady=(0, 10))
        print("[DEBUG - AddStudentPage] Name widgets created and packed.") # Debug print


        # Department
        ttk.Label(form_frame, text="Department:").pack(pady=(0, 2))
        self.form_department_entry = ttk.Entry(form_frame, width=40)
        self.form_department_entry.pack(pady=(0, 10))
        print("[DEBUG - AddStudentPage] Department widgets created and packed.") # Debug print


        # Face Capture Section
        capture_frame = ttk.LabelFrame(form_frame, text="Face Capture", padding="10")
        capture_frame.pack(fill="x", pady=10)
        capture_frame.grid_columnconfigure(0, weight=1) # Video label column
        capture_frame.grid_rowconfigure(0, weight=0) # Buttons row
        capture_frame.grid_rowconfigure(1, weight=1) # Video label row
        capture_frame.grid_rowconfigure(2, weight=0) # Count label row
        print("[DEBUG - AddStudentPage] Face Capture LabelFrame created and packed with fill='x'.") # Debug print

        # --- Capture and Save Buttons Frame (New Location) ---
        capture_buttons_frame = ttk.Frame(capture_frame)
        capture_buttons_frame.grid(row=0, column=0, pady=(0, 5), sticky="ew") # Placed at row 0
        capture_buttons_frame.grid_columnconfigure(0, weight=1)
        capture_buttons_frame.grid_columnconfigure(1, weight=1)
        capture_buttons_frame.grid_columnconfigure(2, weight=1)
        capture_buttons_frame.grid_columnconfigure(3, weight=1) # Added weight for the Save button column
        print("[DEBUG - AddStudentPage] Capture and Save buttons frame created and gridded at row 0.") # Debug print


        self.start_capture_button = ttk.Button(capture_buttons_frame, text="Start Camera", command=self.start_capture_multiple)
        self.start_capture_button.grid(row=0, column=0, padx=5, sticky="ew") # Placed at column 0
        print("[DEBUG - AddStudentPage] Start Camera button created and gridded.") # Debug print

        self.manual_capture_button = ttk.Button(capture_buttons_frame, text="Capture Image (s)",
                                                  command=lambda: manual_capture(self.cap, self.current_student_id, self.capture_count_label, self.controller, self.known_faces_dir))
        self.manual_capture_button.grid(row=0, column=1, padx=5, sticky="ew") # Placed at column 1
        self.manual_capture_button.config(state="disabled") # Disable until camera starts
        print("[DEBUG - AddStudentPage] Capture Image button created and gridded.") # Debug print

        self.stop_capture_button = ttk.Button(capture_buttons_frame, text="Stop Camera", command=self.stop_camera)
        self.stop_capture_button.grid(row=0, column=2, padx=5, sticky="ew") # Placed at column 2
        self.stop_capture_button.config(state="disabled") # Disable until camera starts
        print("[DEBUG - AddStudentPage] Stop Camera button created and gridded.") # Debug print

        self.save_button = ttk.Button(capture_buttons_frame, text="Save Student", command=self.save_student)
        self.save_button.grid(row=0, column=3, padx=5, sticky="ew") # Placed at column 3
        print("[DEBUG - AddStudentPage] Save Student button created and gridded in button frame.") # Debug print


        self.capture_video_label = tk.Label(capture_frame, bg="gray") # Placeholder for video feed
        self.capture_video_label.grid(row=1, column=0, sticky="nsew", pady=5, padx=5) # Placed at row 1
        self.capture_video_label.config(width=300, height=200) # Added minimum size
        print("[DEBUG - AddStudentPage] Capture video label created and gridded at row 1.") # Debug print


        self.capture_count_label = ttk.Label(capture_frame, text="Images Captured: 0")
        self.capture_count_label.grid(row=2, column=0, pady=(0, 5)) # Placed at row 2
        print("[DEBUG - AddStudentPage] Capture count label created and gridded at row 2.") # Debug print

        # Bind 's' key to manual capture when the form window is focused
        self.student_form_window.bind('s', lambda event=None: manual_capture(self.cap, self.current_student_id, self.capture_count_label, self.controller, self.known_faces_dir)) # Pass known_faces_dir
        print("[DEBUG - AddStudentPage] Key binding for 's' added.") # Debug print


        # --- Populate form if editing ---
        if student_id:
            print(f"[DEBUG - AddStudentPage] Populating form for editing student ID: {student_id}") # Debug print
            students = load_students_from_db(self.db_path, student_id)
            if students and student_id in students:
                data = students[student_id]
                self.form_name_entry.insert(0, data["name"])
                self.form_department_entry.insert(0, data["department"])

                student_face_dir_relative = data.get("face_image_dir")
                if student_face_dir_relative:
                     student_face_dir_absolute = os.path.join(self.known_faces_dir, student_face_dir_relative)
                     if os.path.exists(student_face_dir_absolute):
                          existing_files = [f for f in os.listdir(student_face_dir_absolute) if os.path.isfile(os.path.join(student_face_dir_absolute, f)) and f.lower().endswith(('.jpg', '.png', '.jpeg'))]
                          if hasattr(self.capture_count_label, 'winfo_exists') and self.capture_count_label.winfo_exists():
                               self.capture_count_label.config(text=f"Images Captured: {len(existing_files)}")
                          print(f"[DEBUG - AddStudentPage] Populated form with {len(existing_files)} existing images count from {student_face_dir_absolute}.") # Debug print
                     else:
                          if hasattr(self.capture_count_label, 'winfo_exists') and self.capture_count_label.winfo_exists():
                               self.capture_count_label.config(text="Images Captured: 0 (Directory not found)")
                          print(f"[DEBUG - AddStudentPage] Populated form, but student directory not found: {student_face_dir_absolute}") # Debug print
                else:
                     if hasattr(self.capture_count_label, 'winfo_exists') and self.capture_count_label.winfo_exists():
                          self.capture_count_label.config(text="Images Captured: 0 (Directory path not in DB)")
                     print(f"[DEBUG - AddStudentPage] Populated form, but face_image_dir not found in DB for student {student_id}.") # Debug print

            else:
                if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                     messagebox.showerror("Error", f"Could not load data for student ID: {student_id}", parent=self.student_form_window)
                print(f"[DEBUG - AddStudentPage] Error loading data for student ID {student_id}, closing window.") # Debug print
                if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                     self.student_form_window.destroy()
                self.student_form_window = None
                return

        else:
            print("[DEBUG - AddStudentPage] Opening form for adding new student.") # Debug print


        # Center the window after creating widgets
        self.student_form_window.update_idletasks() # Update window geometry information
        width = self.student_form_window.winfo_width()
        height = self.student_form_window.winfo_height()
        x = (self.student_form_window.winfo_screenwidth() // 2) - (width // 2)
        y = (self.student_form_window.winfo_screenheight() // 2) - (height // 2)
        self.student_form_window.geometry(f'{width}x{height}+{x}+{y}')
        print("[DEBUG - AddStudentPage] Student form window centered.") # Debug print

        # Set focus to the first entry field
        self.form_student_id_entry.focus_set()
        print("[DEBUG - AddStudentPage] Focus set to Student ID entry.") # Debug print

        # Set protocol for closing the Toplevel window
        self.student_form_window.protocol("WM_DELETE_WINDOW", lambda: self.close_student_form_window(ask_confirm=True))


    def start_capture_multiple(self):
        """Starts the webcam feed and face detection in a separate thread."""
        print("[DEBUG - AddStudentPage] Starting camera capture...")
        student_id_input = self.form_student_id_entry.get().strip() # Get the ID from the entry

        # Determine if we are adding or editing
        is_editing = self.form_student_id_entry.cget("state") == "disabled"

        # --- Explicit Validation for Student ID ---
        if not student_id_input:
            # Check if the window still exists before showing the messagebox
            if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                messagebox.showwarning("Input Error", "Student ID cannot be empty.", parent=self.student_form_window)
            print("[DEBUG - AddStudentPage] Start capture failed: Student ID is empty.") # Debug print
            return

        # Validate Student ID format to avoid file path issues
        if not ALLOWED_ID_CHARS.fullmatch(student_id_input):
             # Check if the window still exists before showing the messagebox
             if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                  messagebox.showwarning("Input Error", "Student ID contains invalid characters. Use only letters, numbers, hyphens (-), and underscores (_).", parent=self.student_form_window)
             print(f"[DEBUG - AddStudentPage] Start capture failed: Invalid characters in Student ID: {student_id_input}") # Debug print
             return
        # --- End of Validation ---


        # Set self.current_student_id based on whether adding or editing
        # This is done AFTER validation
        self.current_student_id = student_id_input # Use the entered/existing ID
        print(f"[DEBUG - AddStudentPage] Setting self.current_student_id for capture: {self.current_student_id}") # Debug print

        # Ensure the student directory exists even before saving to DB for capture
        # Use the stored known_faces_dir
        student_face_dir_absolute = os.path.join(self.known_faces_dir, self.current_student_id)
        os.makedirs(student_face_dir_absolute, exist_ok=True)
        print(f"[DEBUG - AddStudentPage] Ensured directory exists for capture: {student_face_dir_absolute}") # Debug print

        # Update count label based on existing images in the directory
        if os.path.exists(student_face_dir_absolute):
             existing_files = [f for f in os.listdir(student_face_dir_absolute) if os.path.isfile(os.path.join(student_face_dir_absolute, f)) and f.lower().endswith(('.jpg', '.png', '.jpeg'))]
             # Check if the count label exists before updating
             if hasattr(self.capture_count_label, 'winfo_exists') and self.capture_count_label.winfo_exists():
                  self.capture_count_label.config(text=f"Images Captured: {len(existing_files)}")
             print(f"[DEBUG - AddStudentPage] Updated image count label to {len(existing_files)} based on existing files.") # Debug print
        else:
             # Check if the count label exists before updating
             if hasattr(self.capture_count_label, 'winfo_exists') and self.capture_count_label.winfo_exists():
                  self.capture_count_label.config(text="Images Captured: 0")
             print("[DEBUG - AddStudentPage] Student directory did not exist, image count set to 0.") # Debug print


        if self.cap is None or not self.cap.isOpened():
            print("[DEBUG - AddStudentPage] Attempting to open camera with cv2.VideoCapture(0)...") # Debug print
            self.cap = cv2.VideoCapture(0) # You might need to change this index (0, 1, 2...)

            # --- Added Debugging and Error Handling for Camera Open ---
            if not self.cap.isOpened():
                print("[DEBUG - AddStudentPage] ERROR: Camera failed to open.") # Debug print
                # Check if the window still exists before showing the messagebox
                if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                    messagebox.showerror("Camera Error", "Could not open webcam. Please check camera connection, ensure no other application is using it, and verify permissions.", parent=self.student_form_window)
                self.cap = None # Ensure cap is None if opening fails
                # Update button states if camera fails
                if hasattr(self, 'start_capture_button') and self.start_capture_button.winfo_exists():
                    self.start_capture_button.config(state="normal")
                if hasattr(self, 'manual_capture_button') and self.manual_capture_button.winfo_exists():
                    self.manual_capture_button.config(state="disabled")
                if hasattr(self, 'stop_capture_button') and self.stop_capture_button.winfo_exists():
                    self.stop_capture_button.config(state="disabled")
                # Clear current_student_id if camera fails for a new student
                if is_editing: # Check if we were trying to edit
                     # If editing and camera fails, keep the ID.
                     # If adding and camera fails, clear the ID.
                     pass # self.current_student_id is already set correctly or None
                else: # If adding a new student
                     self.current_student_id = None # Reset ID if camera fails for a new entry
                     print("[DEBUG - AddStudentPage] Camera failed for new student, resetting current_student_id to None.")
                return
            else:
                 print("[DEBUG - AddStudentPage] Camera opened successfully.") # Debug print
                 # Check if camera is actually returning frames immediately after opening
                 ret, frame = self.cap.read()
                 if not ret or frame is None:
                      print("[DEBUG - AddStudentPage] WARNING: Camera opened but no frame received immediately. Check camera or drivers.") # Debug print
                      # Check if the window still exists before showing the messagebox
                      if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                           messagebox.showwarning("Camera Warning", "Camera opened, but no video feed received. Recognition/capture may not work correctly. Check camera or drivers.", parent=self.student_form_window)
                      # Don't return here, let the thread start to see if frames appear later, but warn the user.
                 else:
                      print("[DEBUG - AddStudentPage] Camera returned a frame immediately.") # Debug print
                      # Release the test frame to free memory
                      del frame
            # --- End of Added Debugging ---


        # Reset stop event and start the capture thread
        self.stop_capture_event.clear()
        print("[DEBUG - AddStudentPage] Starting capture processing thread...") # Debug print

        # --- Pass the capture_window reference and the now-set self.current_student_id ---
        # self.current_student_id is now guaranteed to be a non-empty string with allowed characters if we reached here.
        # Pass the current self.current_student_id to the thread function
        thread_student_id = self.current_student_id
        print(f"[DEBUG - AddStudentPage] Passing student ID '{thread_student_id}' and known_faces_dir '{self.known_faces_dir}' to capture thread.") # Debug print
        # process_capture_frames now needs known_faces_dir
        self.capture_thread = threading.Thread(target=lambda: process_capture_frames(
            self.cap,
            self.stop_capture_event,
            self.capture_video_label, # Pass the video label
            self.capture_count_label, # Pass the count label
            thread_student_id, # Pass the validated student ID to the thread
            self.controller, # Pass the controller for after() calls
            self.student_form_window, # Pass the capture_window reference here
            self.known_faces_dir # Pass the known_faces_dir
        ), daemon=True) # daemon=True allows thread to exit with app
        # -----------------------------------------------------------------

        self.capture_thread.start()
        print("[DEBUG - AddStudentPage] Capture processing thread started.") # Debug print


        # Update button states - Added checks here
        if hasattr(self, 'start_capture_button') and self.start_capture_button.winfo_exists():
            self.start_capture_button.config(state="disabled")
        if hasattr(self, 'manual_capture_button') and self.manual_capture_button.winfo_exists():
            self.manual_capture_button.config(state="normal")
        if hasattr(self, 'stop_capture_button') and self.stop_capture_button.winfo_exists():
            self.stop_capture_button.config(state="normal")
        # Ensure the Save button is enabled when capture starts (as user can save after stopping)
        if hasattr(self, 'save_button') and self.save_button.winfo_exists():
             self.save_button.config(state="normal") # Enable the save button
        print("[DEBUG - AddStudentPage] Capture button states updated.") # Debug print


    # --- New method to stop the camera feed and thread ---
    def stop_camera(self):
        """Stops the webcam feed and capture thread without closing the window."""
        print("[DEBUG - AddStudentPage] Stopping camera feed from AddStudentPage...") # Debug print

        # Call the logic function to stop the thread and release the camera
        if hasattr(self, 'capture_thread') and self.capture_thread and self.capture_thread.is_alive():
             print("[DEBUG - AddStudentPage] Signaling capture thread to stop...") # Debug print
             # Pass the stop event and camera object to the logic function
             stop_capture_thread(self.stop_capture_event, self.cap)
             # Wait for the thread to finish (optional, but good practice)
             # self.capture_thread.join(timeout=1.0) # Give it a short time to finish
             # print("[DEBUG - AddStudentPage] Capture thread joined (if alive).") # Debug print
        else:
             print("[DEBUG - AddStudentPage] Capture thread was not running.")

        # Release the camera resource (redundant if stop_capture_thread does it, but safer)
        if self.cap and self.cap.isOpened():
            self.cap.release()
            print("[DEBUG - AddStudentPage] Webcam released in AddStudentPage.stop_camera.") # Debug print
        self.cap = None # Set cap to None

        # Update button states - Added checks here to prevent TclError
        # Only update button states if the form window still exists
        if hasattr(self, 'student_form_window') and self.student_form_window is not None and self.student_form_window.winfo_exists():
            if hasattr(self, 'start_capture_button') and self.start_capture_button.winfo_exists():
                self.start_capture_button.config(state="normal")
            if hasattr(self, 'manual_capture_button') and self.manual_capture_button.winfo_exists():
                self.manual_capture_button.config(state="disabled")
            if hasattr(self, 'stop_capture_button') and self.stop_capture_button.winfo_exists():
                self.stop_capture_button.config(state="disabled")
            # The Save button remains enabled after stopping capture
            if hasattr(self, 'save_button') and self.save_button.winfo_exists():
                 self.save_button.config(state="normal") # Ensure save button is enabled
            print("[DEBUG - AddStudentPage] Capture button states updated after stop.")
        else:
             print("[DEBUG - AddStudentPage] Form window already destroyed, skipping button state update.") # Debug print


        # Clear the video label (optional) - Added check here too
        if hasattr(self, 'capture_video_label') and self.capture_video_label.winfo_exists():
            self.capture_video_label.config(image='')
            self.capture_video_label.imgtk = None # Remove reference to prevent garbage collection
            print("[DEBUG - AddStudentPage] Video label cleared.") # Debug print

        print("[DEBUG - AddStudentPage] AddStudentPage.stop_camera finished.") # Debug print
    # -------------------------------------------------------------


    def save_student(self):
        """Saves new or updated student information and face data to the database."""
        # --- Added Debug Print ---
        print("[DEBUG - AddStudentPage] save_student method called.")
        # -------------------------
        print("[DEBUG - AddStudentPage] Saving student...") # Debug print
        student_id = self.form_student_id_entry.get().strip()
        name = self.form_name_entry.get().strip()
        department = self.form_department_entry.get().strip()

        # Determine if we are adding or editing
        is_editing = self.form_student_id_entry.cget("state") == "disabled"

        # --- Validation ---
        if not student_id or not name or not department:
            # Check if the window still exists before showing the messagebox
            if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                messagebox.showwarning("Input Error", "Please fill in Student ID, Name, and Department.", parent=self.student_form_window)
            print("[DEBUG - AddStudentPage] Save failed: Missing required fields.") # Debug print
            return

        # Validate Student ID format before saving
        if not ALLOWED_ID_CHARS.fullmatch(student_id):
             # Check if the window still exists before showing the messagebox
             if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                  messagebox.showwarning("Input Error", "Student ID contains invalid characters. Use only letters, numbers, hyphens (-), and underscores (_).", parent=self.student_form_window)
             print(f"[DEBUG - AddStudentPage] Save failed: Invalid characters in Student ID: {student_id}") # Debug print
             return


        # For adding a *new* student, ensure face images have been captured
        if not is_editing:
             # Use the stored known_faces_dir
             student_face_dir_absolute = os.path.join(self.known_faces_dir, student_id)
             # Check if the directory exists AND contains image files
             if not os.path.exists(student_face_dir_absolute) or not any(f.lower().endswith(('.jpg', '.png', '.jpeg')) for f in os.listdir(student_face_dir_absolute)):
                 # Check if the window still exists before showing the messagebox
                 if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                      messagebox.showwarning("Face Capture Required", f"Please capture face images for student ID '{student_id}' before saving a NEW student.", parent=self.student_form_window)
                 print(f"[DEBUG - AddStudentPage] Save failed: No images found for new student {student_id}.") # Debug print
                 return
             else:
                 print(f"[DEBUG - AddStudentPage] Images found for new student {student_id}. Proceeding with save.") # Debug print
        # Note: For editing, we don't strictly require *new* images, but the existing directory should ideally exist.
        # The save_student_to_db handles updating the record even if no new images were taken during the edit session.


        # Save student data to the database
        # Pass the face_image_dir explicitly, even though DB defaults it, for clarity
        # The directory path is relative to the KNOWN_FACES_DIR
        student_face_dir_relative = student_id # The directory name is the student ID
        print(f"[DEBUG - AddStudentPage] Calling save_student_to_db with ID: '{student_id}', Name: '{name}', Dept: '{department}', Dir: '{student_face_dir_relative}' using DB: {self.db_path}") # Debug print

        # Call the database function to save/update the student record
        # Pass the db_path and known_faces_dir
        if save_student_to_db(self.db_path, student_id, name, department, self.known_faces_dir):
            # Check if the window still exists before showing the messagebox
            if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                 messagebox.showinfo("Success", "Student information saved successfully!", parent=self.student_form_window)
            print(f"[DEBUG - AddStudentPage] Student {student_id} saved to DB.") # Debug print

            self.load_students() # Refresh the student list in the main Add Student page
            # Removed list_students_with_images() call here

            # Reload known faces after saving a student (crucial for recognition)
            # Call load_known_faces_instance on the Home page via the controller
            # Add a small delay to ensure the database and files are fully written/closed
            if "Home" in self.controller.pages and hasattr(self.controller.pages["Home"], 'load_known_faces_instance'):
                 print("[DEBUG - AddStudentPage] Scheduling known faces reload after save.") # Debug print
                 # Pass the known_faces_dir and db_path to load_known_faces_instance
                 self.controller.after(200, self.controller.pages["Home"].load_known_faces_instance) # Add a small delay


            # --- Stop camera and close the form window after saving ---
            # Stop camera only if it's currently running
            if self.cap is not None and self.cap.isOpened():
                 self.stop_camera() # Stop the camera first
            self.close_student_form_window(ask_confirm=False) # Close without asking for confirmation
            # ----------------------------------------------------------

        else:
            # This error might occur if the student_id already exists when adding a new student
            # or if there's a general database error.
            error_message = "Could not save student information."
            # The save_student_to_db function should ideally return a specific error code
            # or message if the ID already exists. For now, we'll add a general hint.
            if not is_editing: # If adding a new student
                 error_message += " Student ID might already exist."
            error_message += " A database error might have occurred."
            # Check if the window still exists before showing the messagebox
            if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                 messagebox.showerror("Error", error_message, parent=self.student_form_window)
            print(f"[DEBUG - AddStudentPage] Save failed for student {student_id}: DB error or ID exists.") # Debug print


    def delete_selected_student(self):
        """Deletes the selected student(s) from the database and removes their images."""
        print("[DEBUG - AddStudentPage] Deleting selected student(s)...") # Debug print
        selected_items = self.student_tree.selection()
        if not selected_items:
            messagebox.showwarning("No Selection", "Please select at least one student to delete.", parent=self)
            return

        student_ids_to_delete = []
        student_names_to_delete = []
        for item in selected_items:
            student_id = self.student_tree.item(item, "values")[1]
            student_name = self.student_tree.item(item, "values")[2]
            student_ids_to_delete.append(student_id)
            student_names_to_delete.append(f"{student_name} ({student_id})")

        # Fixed the f-string issue by concatenating strings explicitly
        confirm_message = (
            "Are you sure you want to delete the following student(s)?\n\n"
            + "\n".join(student_names_to_delete) + "\n\n"
            + "This will also delete their associated face images and access log entries."
        )

        if messagebox.askyesno("Confirm Deletion", confirm_message, parent=self):
            deleted_count = 0
            failed_count = 0
            failed_students = []

            for student_id in student_ids_to_delete:
                print(f"[DEBUG - AddStudentPage] Attempting to delete student {student_id}.") # Debug print
                if delete_student_from_db(self.db_path, student_id, self.known_faces_dir): # Pass known_faces_dir
                    deleted_count += 1
                else:
                    failed_count += 1
                    failed_students.append(student_id)

            if deleted_count > 0:
                success_message = f"Successfully deleted {deleted_count} student(s)."
                if failed_count > 0:
                    success_message += f"\n\nFailed to delete {failed_count} student(s): {', '.join(failed_students)}"
                    messagebox.showwarning("Deletion Complete (with issues)", success_message, parent=self)
                else:
                    messagebox.showinfo("Deletion Complete", success_message, parent=self)
                print(f"[DEBUG - AddStudentPage] Deletion summary: {success_message}")
                self.load_students() # Refresh the student list
                # Reload known faces after deleting students
                if "Home" in self.controller.pages and hasattr(self.controller.pages["Home"], 'load_known_faces_instance'):
                     print("[DEBUG - AddStudentPage] Scheduling known faces reload after delete.") # Debug print
                     self.controller.after(200, self.controller.pages["Home"].load_known_faces_instance)
            else:
                messagebox.showerror("Deletion Failed", "No students were deleted. See console for details.", parent=self)
                print("[DEBUG - AddStudentPage] No students were deleted.")
        else:
            print("[DEBUG - AddStudentPage] Deletion cancelled by user.")


    def close_student_form_window(self, ask_confirm=False):
        """Closes the student add/edit form window."""
        print(f"[DEBUG - AddStudentPage] Attempting to close student form window (ask_confirm={ask_confirm})...") # Debug print

        # --- Stop camera capture BEFORE destroying the window ---
        # Check if the capture thread is running and the window still exists
        if hasattr(self, 'capture_thread') and self.capture_thread and self.capture_thread.is_alive() and \
           hasattr(self, 'student_form_window') and self.student_form_window is not None and self.student_form_window.winfo_exists():
             print("[DEBUG - AddStudentPage] Stopping capture before closing form window.") # Debug print
             # Call the local stop_camera method which uses stop_capture_thread
             self.stop_camera()
             # Add a small delay to give the thread time to fully stop
             time.sleep(0.1)


        # --- Proceed with normal closing ---
        print("[DEBUG - AddStudentPage] Proceeding with normal window close.") # Debug print
        # Check if the window still exists before trying to destroy it
        if hasattr(self, 'student_form_window') and self.student_form_window is not None and self.student_form_window.winfo_exists():
            if ask_confirm:
                 # Check if the window still exists before showing the messagebox
                 if hasattr(self.student_form_window, 'winfo_exists') and self.student_form_window.winfo_exists():
                      if messagebox.askyesno("Close Window", "Are you sure you want to close this window? Any unsaved changes will be lost.", parent=self.student_form_window):
                          print("[DEBUG - AddStudentPage] Close confirmed by user.") # Debug print
                          self.student_form_window.destroy()
                          print("[DEBUG - AddStudentPage] Student form window destroyed.") # Debug print
                          self.student_form_window = None # Clear the reference
                      else:
                          print("[DEBUG - AddStudentPage] Close cancelled by user.") # Debug print
                          # do nothing, keep the window open
                 else:
                      print("[DEBUG - AddStudentPage] Student form window no longer exists, skipping close confirmation.") # Debug print
            else:
                print("[DEBUG - AddStudentPage] Closing form window without confirmation.") # Debug print
                self.student_form_window.destroy()
                self.student_form_window = None # Clear the reference
                print("[DEBUG - AddStudentPage] Student form window destroyed.") # Debug print

        else:
             print("[DEBUG - AddStudentPage] Student form window no longer exists, skipping close logic.") # Debug print


    def view_student_images(self, student_id):
        """Opens a new window to display images for the given student ID."""
        print(f"[DEBUG - AddStudentPage] Attempting to view images for student ID: {student_id}") # Debug print

        # Prevent opening multiple viewer windows
        if hasattr(self, 'image_viewer_window') and self.image_viewer_window is not None and self.image_viewer_window.winfo_exists():
            print("[DEBUG - AddStudentPage] Image viewer window already open, bringing to front.") # Debug print
            self.image_viewer_window.lift() # Bring existing window to front
            return

        # Construct the absolute path to the student's image directory using stored known_faces_dir
        student_image_dir = os.path.join(self.known_faces_dir, student_id)
        print(f"[DEBUG - AddStudentPage] Looking for images in directory: {student_image_dir}") # Debug print

        if not os.path.exists(student_image_dir) or not os.path.isdir(student_image_dir):
            messagebox.showwarning("Directory Not Found", f"Image directory not found for student ID: {student_id}", parent=self)
            print(f"[DEBUG - AddStudentPage] Image directory not found: {student_image_dir}") # Debug print
            return

        # Get a list of image files in the directory
        image_files = [f for f in os.listdir(student_image_dir) if os.path.isfile(os.path.join(student_image_dir, f)) and f.lower().endswith(('.jpg', '.png', '.jpeg'))]

        if not image_files:
            messagebox.showinfo("No Images Found", f"No image files found in the directory for student ID: {student_id}", parent=self)
            print(f"[DEBUG - AddStudentPage] No image files found in directory: {student_image_dir}") # Debug print
            return

        # --- Create the Image Viewer Window ---
        self.image_viewer_window = tk.Toplevel(self.controller) # Use controller as parent
        self.image_viewer_window.transient(self.controller) # Keep on top of main window
        self.image_viewer_window.grab_set() # Modal: Prevent interaction with main window
        self.image_viewer_window.title(f"Images for Student: {student_id}")
        self.image_viewer_window.geometry("600x500") # Set a default size

        # Handle window closing
        self.image_viewer_window.protocol("WM_DELETE_WINDOW", self.close_image_viewer_window)

        # Configure grid for the viewer window
        self.image_viewer_window.grid_columnconfigure(0, weight=0) # Listbox column (fixed width)
        self.image_viewer_window.grid_columnconfigure(1, weight=1) # Image display column (expands)
        self.image_viewer_window.grid_rowconfigure(0, weight=1) # Content row

        # --- Left Frame: Image File List ---
        image_list_frame = ttk.Frame(self.image_viewer_window, padding="10")
        image_list_frame.grid(row=0, column=0, sticky="nsew")
        image_list_frame.grid_columnconfigure(0, weight=1)
        image_list_frame.grid_rowconfigure(0, weight=1) # Listbox row

        self.viewer_image_listbox = tk.Listbox(image_list_frame, selectmode=tk.SINGLE)
        self.viewer_image_listbox.grid(row=0, column=0, sticky="nsew")

        # Add a scrollbar to the viewer listbox
        viewer_scrollbar = ttk.Scrollbar(image_list_frame, orient="vertical", command=self.viewer_image_listbox.yview)
        viewer_scrollbar.grid(row=0, column=1, sticky="ns")
        self.viewer_image_listbox.config(yscrollcommand=viewer_scrollbar.set)

        # Populate the viewer listbox with image filenames
        for img_file in sorted(image_files): # Sort files alphabetically
            self.viewer_image_listbox.insert(tk.END, img_file)

        # Bind selection event to display the selected image
        self.viewer_image_listbox.bind("<<ListboxSelect>>", lambda event: self.display_selected_image(student_id))


        # --- Right Frame: Image Display Area ---
        image_display_frame = ttk.Frame(self.image_viewer_window, padding="10")
        image_display_frame.grid(row=0, column=1, sticky="nsew")
        image_display_frame.grid_columnconfigure(0, weight=1) # Image label column
        image_display_frame.grid_rowconfigure(0, weight=1) # Image label row

        self.viewer_image_label = tk.Label(image_display_frame, bg="gray") # Placeholder for image
        self.viewer_image_label.grid(row=0, column=0, sticky="nsew")


        # --- Display the first image by default ---
        if image_files:
            self.viewer_image_listbox.selection_set(0) # Select the first item
            self.display_selected_image(student_id) # Display the first image


        print(f"[DEBUG - AddStudentPage] Image viewer window created for {student_id}.") # Debug print


    def display_selected_image(self, student_id):
        """Displays the image selected in the viewer_image_listbox."""
        print(f"[DEBUG - AddStudentPage] Displaying selected image for {student_id}...") # Debug print
        selected_index = self.viewer_image_listbox.curselection()
        if selected_index:
            selected_filename = self.viewer_image_listbox.get(selected_index[0])
            # Construct the absolute path using stored known_faces_dir
            image_path = os.path.join(self.known_faces_dir, student_id, selected_filename)
            print(f"[DEBUG - AddStudentPage] Loading image file: {image_path}") # Debug print

            if os.path.exists(image_path):
                try:
                    # Load and resize the image
                    img = Image.open(image_path)

                    # Get the size of the image display label's parent frame for dynamic resizing
                    # Need to get the label's actual size, not just request size
                    # --- Check if widget exists before getting dimensions ---
                    if hasattr(self.viewer_image_label, 'winfo_exists') and self.viewer_image_label.winfo_exists():
                        label_width = self.viewer_image_label.winfo_width()
                        label_height = self.viewer_image_label.winfo_height()

                        if label_width > 1 and label_height > 1: # Avoid resizing to 0 or 1
                            img_aspect = img.width / img.height
                            label_aspect = label_width / label_height

                            if img_aspect > label_aspect:
                                new_width = label_width
                                new_height = int(new_width / img_aspect)
                            else:
                                new_height = label_height
                                new_width = int(new_height * img_aspect)

                            if new_width > 0 and new_height > 0:
                                img_resized = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                                imgtk = ImageTk.PhotoImage(image=img_resized)
                                # Update the image label
                                self.viewer_image_label.config(image=imgtk)
                                self.viewer_image_label.imgtk = imgtk # Keep reference!
                                print(f"[DEBUG - AddStudentPage] Displayed image: {selected_filename} (resized to {new_width}x{new_height})") # Debug print
                            else:
                                # If calculated dimensions are invalid, use original image (might not fit)
                                print(f"[DEBUG - AddStudentPage] Calculated resize dimensions invalid ({new_width}x{new_height}), using original size for {selected_filename}.") # Debug print
                                imgtk = ImageTk.PhotoImage(image=img)
                                self.viewer_image_label.config(image=imgtk)
                                self.viewer_image_label.imgtk = imgtk # Keep reference!
                        else:
                             # If label size is not ready, use original image size (might be slow and not fit)
                             print(f"[DEBUG - AddStudentPage] Viewer image label size not ready, using original size for {selected_filename}.") # Debug print
                             imgtk = ImageTk.PhotoImage(image=img)
                             self.viewer_image_label.config(image=imgtk)
                             self.viewer_image_label.imgtk = imgtk # Keep reference!
                    else:
                         print("[DEBUG - AddStudentPage] Viewer image label no longer exists, cannot display image.") # Debug print


                except Exception as e:
                    print(f"[DEBUG - AddStudentPage] Error loading or displaying image {image_path}: {e}") # Debug print
                    # Check if the label exists before updating
                    if hasattr(self.viewer_image_label, 'winfo_exists') and self.viewer_image_label.winfo_exists():
                         self.viewer_image_label.config(image='') # Clear image on error
                         self.viewer_image_label.imgtk = None # Remove reference
                         # Optionally display an error message on the label itself
                         # self.viewer_image_label.config(text="Error loading image", fg="red")
                    # Optionally show a messagebox (might be annoying if many images fail)
                    # messagebox.showerror("Image Error", f"Could not load image:\n{selected_filename}\n{e}", parent=self.image_viewer_window)

            else:
                print(f"[DEBUG - AddStudentPage] Image file not found: {image_path}") # Debug print
                # Check if the label exists before updating
                if hasattr(self.viewer_image_label, 'winfo_exists') and self.viewer_image_label.winfo_exists():
                     self.viewer_image_label.config(image='') # Clear image if file not found
                     self.viewer_image_label.imgtk = None # Remove reference
                     # Optionally display a "Not Found" message on the label
                     # self.viewer_image_label.config(text="Image Not Found", fg="red")


    def close_image_viewer_window(self):
        """Closes the image viewer window."""
        print("[DEBUG - AddStudentPage] Closing image viewer window.") # Debug print
        # Check if the window exists before destroying it
        if hasattr(self, 'image_viewer_window') and self.image_viewer_window is not None and self.image_viewer_window.winfo_exists():
            self.image_viewer_window.destroy()
            self.image_viewer_window = None # Clear the reference
            print("[DEBUG - AddStudentPage] Image viewer window destroyed.") # Debug print
        else:
             print("[DEBUG - AddStudentPage] Image viewer window no longer exists, skipping close logic.") # Debug print


    # --- Page Lifecycle Methods ---
    # These methods are called by the controller when switching pages

    def on_show(self):
        """Called when the page is shown."""
        print("[DEBUG - AddStudentPage] AddStudentPage shown.")
        self.load_students() # Reload student list every time the page is shown


    def on_hide(self):
        """Called when the page is hidden."""
        print("[DEBUG - AddStudentPage] AddStudentPage hidden.")
        # Stop camera capture if it's running when the page is hidden
        # This prevents the camera from running in the background
        # Check if the form window is open and capture thread is running
        if hasattr(self, 'student_form_window') and self.student_form_window is not None and self.student_form_window.winfo_exists():
             if hasattr(self, 'capture_thread') and self.capture_thread and self.capture_thread.is_alive():
                  print("[DEBUG - AddStudentPage] Stopping capture in form window as AddStudentPage is hidden.")
                  # Call the local stop_camera method
                  self.stop_camera()
                  # Add a small delay to give the thread time to fully stop
                  time.sleep(0.1)

             # If the form window is open (even if capture wasn't running), close it
             if hasattr(self, 'student_form_window') and self.student_form_window is not None and self.student_form_window.winfo_exists():
                  print("[DEBUG - AddStudentPage] Form window open, closing window on page hide.") # Debug print
                  self.student_form_window.destroy()
                  self.student_form_window = None # Clear the reference
                  print("[DEBUG - AddStudentPage] Student form window destroyed on page hide.") # Debug print

        # else: camera capture is not running and form window is not open
