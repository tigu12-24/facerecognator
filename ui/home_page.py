# ui/home_page.py
# This module contains the GUI class for the Home page,
# which handles the main face recognition and meal access process.
# It is refactored to accept data paths externally and fixes NameErrors.
# Includes enhanced debugging around sound playback calls.
# Fixed NameError: name 'student_id' is not defined in process_recognition_frames.
# Fixed Error converting frame for display related to face_locations.
# Ensured both granted and denied sound calls are present.
# Fixed UI layout to prevent result label from causing layout jumps.

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog # Import simpledialog for manual override input
import cv2 # For webcam access
import face_recognition # For face recognition
import numpy as np # For numerical operations (like comparing encodings)
from PIL import Image, ImageTk # For handling images in Tkinter
import threading # For running camera processing in a separate thread
import time # For delays
from datetime import datetime # For timestamps
import os # Needed for path joining
import re # For regex operations in parsing denial reasons

# Import necessary functions from other modules
# We need database functions for logging and checking meal limits
# These functions now require the db_path
from db.database import (
    get_student_name_from_db, check_meal_limit, log_meal_access, log_access_denied, log_access_db # Import log_access_db for manual override
)
# We need face recognition loading functions
# This function now requires known_faces_dir and db_path
from logic.face_recognition import load_known_faces # Import load_known_faces
# We need sound utility functions
# This function now requires the absolute sound file path
from utils.sound import play_sound


# --- Configuration and Paths ---
# Removed base_path, SOUNDS_DIR, DENIED_SOUND, GRANTED_SOUND calculations.
# These paths will be passed to the HomePage instance.

# --- Cooldown Configuration (in seconds) ---
# Time after a successful access (granted or denied) before re-evaluating for the same student
RECOGNITION_COOLDOWN_SECONDS = 5
# Time after displaying any message before clearing the result label
MESSAGE_DISPLAY_DURATION_SECONDS = 3
# Small delay before showing message/playing sound to allow for stable recognition
PRE_DISPLAY_DELAY_SECONDS = 0.5


class HomePage(tk.Frame):
    """
    GUI for the Home page.
    Handles the main face recognition loop, camera feed display,
    and meal access logic.
    It now accepts data paths externally.
    """
    # Modified __init__ to accept db_path, known_faces_dir, and sound_assets_dir
    def __init__(self, parent, controller, db_path, known_faces_dir, sound_assets_dir): # Added sound_assets_dir
        super().__init__(parent)
        self.controller = controller # Reference to the main application controller
        self.db_path = db_path # Store the database file path
        self.known_faces_dir = known_faces_dir # Store the known faces directory path
        self.sound_assets_dir = sound_assets_dir # Store the sound assets directory path
        print(f"[DEBUG - HomePage] Initializing with DB Path: {self.db_path}, Known Faces Dir: {self.known_faces_dir}, Sound Assets Dir: {self.sound_assets_dir}.")


        self.cap = None # Webcam capture object
        self.stop_recognition_event = threading.Event() # Event to signal recognition thread to stop
        self.recognition_thread = None # Thread for face recognition processing

        # Load known faces and their encodings when the Home page is initialized
        # Pass the necessary paths to load_known_faces
        self.known_face_encodings = []
        self.known_face_ids = []
        self.load_known_faces_instance() # Load faces when page is created


        self.create_widgets()

        # Dictionary to store last processed time for each student_id
        # Used for cooldown to prevent rapid repeated messages/logs for the same person
        # Key: student_id (or "Unknown"), Value: datetime object of last processed time
        self.last_processed_time = {}


    def create_widgets(self):
        """Creates the GUI widgets for the Home page."""
        # Configure grid layout for the main frame
        self.grid_columnconfigure(0, weight=1) # Single column

        # --- Adjusted Row Weights for Fixed Bottom Area ---
        # Give the video feed row a weight (e.g., 4)
        self.grid_rowconfigure(0, weight=4)
        # Give the control area row a smaller weight (e.g., 1) or keep 0 and manage height
        # Let's keep weight=0 but ensure the control_frame has a minimum height.
        self.grid_rowconfigure(1, weight=0)
        # --------------------------------------------------


        # Video Feed Label
        self.video_label = tk.Label(self, bg="black") # Placeholder for video feed
        self.video_label.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        # Result and Control Area
        # --- Added a minimum height to the control_frame ---
        control_frame = ttk.Frame(self, height=100) # Set a minimum height (adjust value as needed)
        control_frame.grid_propagate(False) # Prevent this frame from resizing based on its contents
        # --------------------------------------------------
        control_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=10)
        control_frame.grid_columnconfigure(0, weight=1) # Result label column
        control_frame.grid_columnconfigure(1, weight=0) # Buttons column

        # Recognition Result Label
        # Ensure the label can wrap text but doesn't cause the parent frame to resize
        self.result_label = ttk.Label(control_frame, text="Recognition Stopped", font=("Arial", 14), anchor="center", justify="center", wraplength=400) # Reduced font, added justify and wraplength
        self.result_label.grid(row=0, column=0, sticky="nsew", padx=(0, 10)) # Use nsew sticky to fill available space in its cell

        # Buttons Frame
        buttons_frame = ttk.Frame(control_frame)
        buttons_frame.grid(row=0, column=1, sticky="e")

        self.start_button = ttk.Button(buttons_frame, text="Start Recognition", command=self.start_face_recognition)
        self.start_button.grid(row=0, column=0, padx=(0, 5))

        self.stop_button = ttk.Button(buttons_frame, text="Stop Recognition", command=self.stop_face_recognition)
        self.stop_button.grid(row=0, column=1, padx=5)
        self.stop_button.config(state="disabled") # Disable initially

        self.override_button = ttk.Button(buttons_frame, text="Manual Override", command=self.manual_override)
        self.override_button.grid(row=0, column=2, padx=(5, 0))
        self.override_button.config(state="normal") # Always allow manual override


    def load_known_faces_instance(self):
        """
        Loads known face encodings and IDs into the HomePage instance.
        This method can be called externally (e.g., by AddStudentPage)
        to refresh the recognition data.
        Passes the necessary paths to load_known_faces.
        """
        print("[DEBUG - HomePage] Loading known faces for Home page...")
        self.known_face_encodings = []
        self.known_face_ids = []
        if self.known_faces_dir and self.db_path:
             self.known_face_encodings, self.known_face_ids = load_known_faces(self.known_faces_dir, self.db_path)
             print(f"[DEBUG - HomePage] Loaded {len(self.known_face_ids)} known faces.")
        else:
             print("[DEBUG - HomePage] Cannot load known faces: known_faces_dir or db_path not set.")


    def start_face_recognition(self):
        """Starts the webcam feed and face recognition process."""
        print("[DEBUG - HomePage] Starting face recognition...")
        if self.cap is None or not self.cap.isOpened():
            self.cap = cv2.VideoCapture(0) # You might need to change this index (0, 1, 2...)
            if not self.cap.isOpened():
                messagebox.showerror("Camera Error", "Could not open webcam. Please check camera connection and permissions.", parent=self)
                self.cap = None # Ensure cap is None if opening fails
                return

        self.stop_recognition_event.clear()

        self.recognition_thread = threading.Thread(target=lambda: self.process_recognition_frames(
            self.cap,
            self.stop_recognition_event,
            self.video_label,
            self
        ), daemon=True)

        self.recognition_thread.start()

        self.start_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self._update_result_label_reset("Recognition Started...", "black") # Initial status text


    def stop_face_recognition(self):
        """Stops the webcam feed and face recognition thread."""
        print("[DEBUG - HomePage] Stopping face recognition...")
        self.stop_recognition_event.set()

        if self.cap and self.cap.isOpened():
            self.cap.release()
            print("[DEBUG - HomePage] Webcam released in HomePage.")
        self.cap = None

        self.start_button.config(state="normal")
        self.stop_button.config(state="disabled")
        self._update_result_label_reset("Recognition Stopped", "black") # Final status text

        self.video_label.config(image='')
        self.video_label.imgtk = None


    def process_recognition_frames(self, cap, stop_event, video_label, tk_widget):
        """
        Reads frames from the camera, performs face recognition,
        and updates the video feed and result label.
        Runs in a separate thread.
        tk_widget: A reference to a Tkinter widget (like self/HomePage instance)
                   used to schedule UI updates on the main thread.
        Accesses self.db_path, self.sound_assets_dir, etc. from the HomePage instance.
        """
        print("[DEBUG - HomePage] Recognition processing thread started.")
        frame_count = 0

        denied_sound_path = None
        granted_sound_path = None
        if self.sound_assets_dir:
             denied_sound_path = os.path.join(self.sound_assets_dir, 'denied.wav')
             granted_sound_path = os.path.join(self.sound_assets_dir, 'granted.wav')
        else:
             print("[DEBUG - HomePage] sound_assets_dir not set. Sound playback disabled.")

        try:
            while not stop_event.is_set() and cap and cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    print("[DEBUG - HomePage] Failed to read frame from camera during recognition.")
                    continue

                frame_count += 1
                if frame_count % 8 == 0:
                    small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
                    rgb_small_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)

                    face_locations = []
                    face_encodings = []
                    try:
                         face_locations = face_recognition.face_locations(rgb_small_frame)
                         face_encodings = face_recognition.face_encodings(rgb_small_frame, face_locations)
                    except Exception as e:
                         print(f"[DEBUG - HomePage] Error during face location/encoding: {e}. Skipping frame processing for recognition.")
                         face_locations = []
                         face_encodings = []


                    recognized_ids_in_frame = [] # To keep track of who was recognized in this frame

                    for i, face_encoding in enumerate(face_encodings):
                        if not self.known_face_encodings:
                            break

                        try:
                            matches = face_recognition.compare_faces(self.known_face_encodings, face_encoding, tolerance=0.6)
                            face_id = "Unknown"

                            if True in matches:
                                first_match_index = matches.index(True)
                                face_id = self.known_face_ids[first_match_index]
                                recognized_ids_in_frame.append(face_id)
                                # print(f"[DEBUG - HomePage] Match found for ID: {face_id}.")

                                # --- Cooldown Check ---
                                # Check if this student_id is in cooldown for *any* message
                                last_processed = self.last_processed_time.get(face_id)
                                if last_processed and (datetime.now() - last_processed).total_seconds() < RECOGNITION_COOLDOWN_SECONDS:
                                    # print(f"[DEBUG - HomePage] Student {face_id} is in cooldown. Skipping re-evaluation.")
                                    continue # Skip this student's evaluation for this frame

                                # --- Meal Access Logic ---
                                is_allowed, meal_type_or_reason = check_meal_limit(self.db_path, face_id)

                                if is_allowed:
                                    student_name = get_student_name_from_db(self.db_path, face_id)
                                    display_text = f"Access Granted\nfor {student_name} ({face_id})\nMeal: {meal_type_or_reason}"
                                    
                                    # Schedule UI update and sound after a short delay
                                    tk_widget.after(int(PRE_DISPLAY_DELAY_SECONDS * 1000), 
                                                    lambda dt=display_text, color="green", f_id=face_id, m_type=meal_type_or_reason, s_name=student_name: 
                                                        tk_widget._process_granted_access(dt, color, f_id, m_type, s_name, granted_sound_path))
                                    
                                    # Update last processed time for this student_id
                                    self.last_processed_time[face_id] = datetime.now()
                                    # Break from processing other faces in this frame once one is granted
                                    break 

                                else:
                                    student_name = get_student_name_from_db(self.db_path, face_id)
                                    # reason_or_time now contains the time, e.g., "Already had Breakfast today at 07:30"
                                    display_text = f"Access Denied\nfor {student_name} ({face_id})\nReason: {meal_type_or_reason}"
                                    
                                    # Schedule UI update and sound after a short delay
                                    tk_widget.after(int(PRE_DISPLAY_DELAY_SECONDS * 1000), 
                                                    lambda dt=display_text, color="red", f_id=face_id, r_or_t=meal_type_or_reason, s_name=student_name: 
                                                        tk_widget._process_denied_access(dt, color, f_id, s_name, r_or_t, denied_sound_path))
                                    
                                    # Update last processed time for this student_id
                                    self.last_processed_time[face_id] = datetime.now()
                                    # Break from processing other faces in this frame once one is denied
                                    break 

                        except Exception as e:
                             print(f"[DEBUG - HomePage] Error during face comparison or access logic for a face encoding: {e}. Skipping this face encoding.")


                    # --- Handle Unknown Faces (if faces were detected but none were recognized as known) ---
                    # Check if any faces were detected but none of them were recognized
                    if face_locations and not recognized_ids_in_frame and not stop_event.is_set():
                        # Implement a cooldown for logging "Unknown Face"
                        last_processed_unknown = self.last_processed_time.get("Unknown")
                        if last_processed_unknown is None or (datetime.now() - last_processed_unknown).total_seconds() > RECOGNITION_COOLDOWN_SECONDS:
                            print("[DEBUG - HomePage] Unknown face detected.")
                            display_text = "Access Denied\nReason: Unknown Face"
                            
                            # Schedule UI update and sound after a short delay
                            tk_widget.after(int(PRE_DISPLAY_DELAY_SECONDS * 1000), 
                                            lambda dt=display_text, color="red": 
                                                tk_widget._process_unknown_denial(dt, color, denied_sound_path))
                            
                            # Update last processed time for "Unknown"
                            self.last_processed_time["Unknown"] = datetime.now()


                # --- Update the video label with the current frame (with or without drawings) ---
                if frame is not None:
                    try:
                        if face_locations and frame.shape[0] > 0 and frame.shape[1] > 0:
                             original_size_face_locations = [(int(top * 4), int(right * 4), int(bottom * 4), int(left * 4)) for (top, right, bottom, left) in face_locations]

                             for i, (top, right, bottom, left) in enumerate(original_size_face_locations):
                                 cv2.rectangle(frame, (left, top), (right, bottom), (0, 255, 0), 2)

                                 text_to_display = "Face Detected"
                                 if recognized_ids_in_frame and i < len(recognized_ids_in_frame) and recognized_ids_in_frame[i] != "Unknown":
                                      student_name = get_student_name_from_db(self.db_path, recognized_ids_in_frame[i])
                                      text_to_display = f"{student_name}\n({recognized_ids_in_frame[i]})"
                                 # No 'else' here, if not recognized_ids_in_frame, it stays "Face Detected"

                                 (text_width, text_height), baseline = cv2.getTextSize(text_to_display, cv2.FONT_HERSHEY_DUPLEX, 0.5, 1)
                                 text_bg_top = bottom
                                 text_bg_bottom = bottom + text_height + baseline + 5
                                 text_origin_x = left + 6
                                 text_origin_y = bottom + text_height + baseline

                                 text_bg_bottom = min(text_bg_bottom, frame.shape[0])
                                 text_bg_right = min(left + text_width + 10, frame.shape[1])

                                 cv2.rectangle(frame, (left, text_bg_top), (text_bg_right, text_bg_bottom), (0, 255, 0), cv2.FILLED)
                                 y0, dy = text_origin_y, text_height + baseline
                                 for j, line in enumerate(text_to_display.split('\n')):
                                      y = y0 + j * dy
                                      cv2.putText(frame, line, (text_origin_x, y), cv2.FONT_HERSHEY_DUPLEX, 0.5, (255, 255, 255), 1)

                        img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        img = Image.fromarray(img)

                        if hasattr(video_label, 'winfo_exists') and video_label.winfo_exists():
                            label_width = video_label.winfo_width()
                            label_height = video_label.winfo_height()

                            if label_width > 1 and label_height > 1:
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
                                     tk_widget.after(0, lambda: video_label.config(image=imgtk))
                                     tk_widget.after(0, lambda: setattr(video_label, 'imgtk', imgtk))
                                 else:
                                     imgtk = ImageTk.PhotoImage(image=img)
                                     tk_widget.after(0, lambda: video_label.config(image=imgtk))
                                     tk_widget.after(0, lambda: setattr(video_label, 'imgtk', imgtk))
                            else:
                                 imgtk = ImageTk.PhotoImage(image=img)
                                 tk_widget.after(0, lambda: video_label.config(image=imgtk))
                                 tk_widget.after(0, lambda: setattr(video_label, 'imgtk', imgtk))
                        else:
                             pass


                    except Exception as e:
                        print(f"[DEBUG - HomePage] Error converting frame for display during recognition: {e}.")

                else:
                     print("[DEBUG - HomePage] Warning: Frame is None, cannot update video label during recognition.")


                time.sleep(0.01)


        except Exception as thread_e:
            print(f"[DEBUG - HomePage] Exception in recognition processing thread: {thread_e}.")
            tk_widget.after(0, lambda: tk_widget._update_result_label_reset("Recognition Error!", "red")) # Changed to reset method


        finally:
             print("[DEBUG - HomePage] Recognition processing thread stopping.")
             if cap and cap.isOpened():
                 cap.release()
                 print("[DEBUG - HomePage] Webcam released in recognition thread.")


    def _update_result_label(self, text, color):
        """Updates the result label text and color (runs on main thread)."""
        if hasattr(self.result_label, 'winfo_exists') and self.result_label.winfo_exists():
             self.result_label.config(text=text, foreground=color)
             # Schedule to clear the label after MESSAGE_DISPLAY_DURATION_SECONDS
             self.after(int(MESSAGE_DISPLAY_DURATION_SECONDS * 1000), 
                        lambda: self._update_result_label_reset("Recognition Started...", "black")) # Call a different reset method


    def _update_result_label_reset(self, text, color):
        """Resets the result label text and color to default (runs on main thread)."""
        # This method is specifically for resetting the label after a message has been displayed for its duration.
        # It prevents a loop with _update_result_label
        if hasattr(self.result_label, 'winfo_exists') and self.result_label.winfo_exists():
            self.result_label.config(text=text, foreground=color)


    def _process_granted_access(self, display_text, color, student_id, meal_type, student_name, sound_path):
        """Helper to handle granted access actions (UI update, logging, sound)."""
        if hasattr(self.result_label, 'winfo_exists') and self.result_label.winfo_exists():
            # Update the label and schedule its reset
            self._update_result_label(display_text, color)
            
            # Log the meal access
            log_meal_access(self.db_path, student_id=student_id, student_name=student_name, meal_type=meal_type)
            
            # Play sound
            print(f"[DEBUG - HomePage] Attempting to play granted sound: {sound_path}.")
            if sound_path:
                play_sound(sound_path)
        # Update last processed time here as well for safety, if not already updated in main loop
        self.last_processed_time[student_id] = datetime.now()


    def _process_denied_access(self, display_text, color, student_id, student_name, reason_or_time, sound_path):
        """Helper to handle denied access actions (UI update, logging, sound)."""
        if hasattr(self.result_label, 'winfo_exists') and self.result_label.winfo_exists():
            # Update the label and schedule its reset
            self._update_result_label(display_text, color)
            
            # Determine denial meal type for logging
            denial_meal_type = None
            if "Already had" in reason_or_time and "today" in reason_or_time:
                # Extract meal type from reason string, e.g., "Already had Breakfast today at 07:30"
                match = re.search(r"Already had (\w+) today", reason_or_time)
                if match:
                    denial_meal_type = match.group(1).capitalize()
            # For "Daily limit reached" or "Not Meal Time", meal_type can be None for logging

            log_access_denied(self.db_path, student_id=student_id, student_name=student_name, meal_type=denial_meal_type, reason=reason_or_time)
            
            # Play sound
            print(f"[DEBUG - HomePage] Attempting to play denied sound: {sound_path}.")
            if sound_path:
                play_sound(sound_path)
        # Update last processed time here as well for safety
        self.last_processed_time[student_id] = datetime.now()

    def _process_unknown_denial(self, display_text, color, sound_path):
        """Helper to handle unknown face denial actions (UI update, logging, sound)."""
        if hasattr(self.result_label, 'winfo_exists') and self.result_label.winfo_exists():
            # Update the label and schedule its reset
            self._update_result_label(display_text, color)
            
            # Log the unknown face denial
            log_access_denied(self.db_path, student_id="Unknown", student_name="Unknown", meal_type=None, reason="Unknown Face")
            
            # Play sound
            print(f"[DEBUG - HomePage] Attempting to play denied sound for unknown face: {sound_path}.")
            if sound_path:
                play_sound(sound_path)
        # Update last processed time for "Unknown"
        self.last_processed_time["Unknown"] = datetime.now()


    def manual_override(self):
        """Handles the manual override process."""
        print("[DEBUG - HomePage] Manual override initiated.")
        student_id = simpledialog.askstring("Manual Override", "Enter Student ID:", parent=self)

        if student_id is not None:
            student_id = student_id.strip()
            print(f"[DEBUG - HomePage] User entered student ID: '{student_id}'.") # Added debug print
            if student_id:
                print(f"[DEBUG - HomePage] Manual override processing ID: {student_id}.") # Added debug print

                student_name = get_student_name_from_db(self.db_path, student_id)
                print(f"[DEBUG - HomePage] get_student_name_from_db returned: '{student_name}' for ID '{student_id}'.") # Added debug print
                
                # Check meal limit will also return the meal_type if granted or reason if denied
                is_allowed, meal_type_or_reason = check_meal_limit(self.db_path, student_id)
                print(f"[DEBUG - HomePage] check_meal_limit result for {student_id}: is_allowed={is_allowed}, meal_type_or_reason='{meal_type_or_reason}'.")

                admin_username = self.controller.logged_in_admin.get('username', 'Unknown Admin')
                print(f"[DEBUG - HomePage] Admin username for logging: {admin_username}.") # Added debug print

                # Handle case where student_id might not exist at all
                # get_student_name_from_db returns the student_id itself if not found in the students table
                # Check for the specific unknown student reason
                if student_name == student_id and "Access Denied - Unknown Student" in meal_type_or_reason: 
                    print(f"[DEBUG - HomePage] Manual override denied: Student ID {student_id} not found in DB.")
                    messagebox.showwarning("Student Not Found", f"Student ID {student_id} not found in the database.", parent=self)
                    # Log as Manual Override Denied - Student ID Not Found
                    log_access_db(self.db_path, student_id, "Unknown", "Manual Override Denied", reason="Student ID Not Found", performed_by_admin=admin_username)
                elif is_allowed:
                    print(f"[DEBUG - HomePage] Manual override: Access GRANTED for {student_id}.") # Added debug print
                    # Access Granted
                    display_text = f"Manual Override: Access Granted\nfor {student_name} ({student_id})\nMeal: {meal_type_or_reason}"
                    
                    # Log the access with the meal_type (which is in meal_type_or_reason)
                    log_meal_access(self.db_path, student_id=student_id, student_name=student_name, meal_type=meal_type_or_reason, performed_by_admin=admin_username)
                    print(f"[DEBUG - HomePage] Logged manual override granted for {student_id}.") # Added debug print
                    
                    print(f"[DEBUG - HomePage] Manual override attempting to play granted sound: {self.sound_assets_dir}/granted.wav.") # Added debug print
                    if self.sound_assets_dir: # Use self.sound_assets_dir to construct path
                         granted_sound_path = os.path.join(self.sound_assets_dir, 'granted.wav')
                         play_sound(granted_sound_path)
                    
                    print(f"[DEBUG - HomePage] Displaying success messagebox for {student_id}.") # Added debug print
                    messagebox.showinfo("Override Successful", f"Meal access manually granted for {student_name} ({student_id}).", parent=self)
                    self._update_result_label(display_text, "blue") # Update UI after success dialog
                    print(f"[DEBUG - HomePage] UI updated for manual override granted for {student_id}.") # Added debug print

                else:
                    print(f"[DEBUG - HomePage] Manual override: Access DENIED for {student_id}.") # Added debug print
                    # Access Denied (by meal limit logic)
                    display_text = f"Manual Override: Access Denied\nfor {student_name} ({student_id})\nReason: {meal_type_or_reason}"
                    
                    # Log the denial with the meal_type (if applicable) or reason
                    denial_meal_type = None
                    # Attempt to parse meal type from reason string
                    if "Already had" in meal_type_or_reason:
                        match = re.search(r"Already had (\w+) today", meal_type_or_reason)
                        if match:
                            denial_meal_type = match.group(1).capitalize()
                    # For "Daily limit reached" or "Not Meal Time", meal_type can be None for logging
                    
                    log_access_denied(self.db_path, student_id=student_id, student_name=student_name, meal_type=denial_meal_type, reason=meal_type_or_reason, performed_by_admin=admin_username)
                    print(f"[DEBUG - HomePage] Logged manual override denied for {student_id}.") # Added debug print
                    
                    print(f"[DEBUG - HomePage] Manual override attempting to play denied sound: {self.sound_assets_dir}/denied.wav.") # Added debug print
                    if self.sound_assets_dir: # Use self.sound_assets_dir to construct path
                         denied_sound_path = os.path.join(self.sound_assets_dir, 'denied.wav')
                         play_sound(denied_sound_path)
                    
                    print(f"[DEBUG - HomePage] Displaying warning messagebox for {student_id}.") # Added debug print
                    messagebox.showwarning("Override Denied", f"Manual override denied for {student_id}.\nReason: {meal_type_or_reason}", parent=self)
                    self._update_result_label(display_text, "red") # Update UI after warning dialog
                    print(f"[DEBUG - HomePage] UI updated for manual override denied for {student_id}.") # Added debug print

                # Trigger log refresh on Access Log page after any manual override attempt (granted or denied by limit)
                if "AccessLog" in self.controller.pages and hasattr(self.controller.pages["AccessLog"], 'refresh_log'):
                    print("[DEBUG - HomePage] Scheduling AccessLog page refresh.") # Added debug print
                    self.controller.after(0, self.controller.pages["AccessLog"].refresh_log)

            else:
                print("[DEBUG - HomePage] Manual override input was empty.") # Debug print
                messagebox.showwarning("Input Error", "Student ID cannot be empty.", parent=self)
        else:
            print("[DEBUG - HomePage] Manual override cancelled by user.") # Debug print
            messagebox.showinfo("Override Cancelled", "Manual override cancelled.", parent=self)


    # --- Page Lifecycle Methods ---
    # These methods are called by the controller when switching pages

    def on_show(self):
        """Called when the page is shown."""
        print("[DEBUG - HomePage] HomePage shown.")
        # self.start_face_recognition() # Uncomment this line to auto-start recognition

    def on_hide(self):
        """Called when the page is hidden."""
        print("[DEBUG - HomePage] HomePage hidden.")
        self.stop_face_recognition()
