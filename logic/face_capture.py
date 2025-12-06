# logic/face_capture.py
# This module contains the core functions for face capture during student enrollment.
# It is refactored to accept the known_faces_dir externally.

import tkinter as tk
from tkinter import messagebox # Import messagebox here! Ensure this is at the top.
import cv2 # For webcam access and image processing
import face_recognition # For face detection during capture
from datetime import datetime # For timestamps
import os # For path joining and directory creation
# Removed sys import as base_path calculation is removed
import time # For delays
import numpy as np # For handling arrays (like encodings)
from PIL import Image, ImageTk # For handling images in Tkinter
import threading # For managing capture threads

# --- Configuration and Paths ---
# Removed base_path and KNOWN_FACES_DIR calculation.
# The known_faces_dir will be passed to the functions that need it.


def process_capture_frames(cap, stop_event, video_label, count_label, student_id, controller, capture_window, known_faces_dir):
    """
    Processes frames from the webcam, displays them, and detects faces.
    Runs in a separate thread.
    Accepts the absolute path to the known faces directory.
    """
    # --- Added Debug Print for received student_id and known_faces_dir ---
    print(f"[DEBUG - Capture Logic] process_capture_frames thread started for student ID: {student_id}, Known Faces Dir: {known_faces_dir}")
    # --------------------------------------------------------------------

    # Ensure student_id is valid before starting the loop
    if student_id is None or not student_id.strip():
        print("[DEBUG - Capture Logic] Invalid student_id received, stopping capture thread.") # Debug print
        # Show an error message on the main thread
        # Check if capture_window still exists before showing message
        if hasattr(capture_window, 'winfo_exists') and capture_window.winfo_exists():
             controller.after(0, lambda: messagebox.showerror("Capture Error", "Invalid Student ID provided for capture.", parent=capture_window))
        stop_event.set() # Signal to stop immediately
        if cap and cap.isOpened():
             cap.release() # Release camera if it was opened
        return # Exit the thread

    # Construct the directory path for the student's images using the provided known_faces_dir
    student_face_dir = os.path.join(known_faces_dir, student_id)
    os.makedirs(student_face_dir, exist_ok=True) # Ensure directory exists

    print(f"[DEBUG - Capture Logic] Image save directory set to: {student_face_dir}") # Debug print


    while not stop_event.is_set():
        ret, frame = cap.read()
        if not ret:
            print("[DEBUG - Capture Logic] Failed to read frame from camera.") # Debug print
            # Handle camera disconnection or error
            # Check if capture_window still exists before showing message
            if hasattr(capture_window, 'winfo_exists') and capture_window.winfo_exists():
                 controller.after(0, lambda: messagebox.showerror("Camera Error", "Failed to read frame from camera. Please check connection.", parent=capture_window))
            stop_event.set() # Signal to stop
            break # Exit the loop

        # Convert the frame from BGR (OpenCV default) to RGB (face_recognition uses RGB)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # Find all face locations in the current frame
        face_locations = face_recognition.face_locations(rgb_frame)

        # Draw rectangles around detected faces (optional, for visualization)
        for top, right, bottom, left in face_locations:
            cv2.rectangle(frame, (left, top), (right, bottom), (0, 255, 0), 2) # Green rectangle

        # Convert the OpenCV frame to a Pillow Image
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        # Convert the Pillow Image to a Tkinter PhotoImage

        # --- Check if video_label exists before updating UI ---
        if hasattr(video_label, 'winfo_exists') and video_label.winfo_exists():
             imgtk = ImageTk.PhotoImage(image=img)

             # Update the video label in the Tkinter window (must be done on the main thread)
             # Use controller.after to schedule the update on the main thread
             controller.after(0, lambda: video_label.config(image=imgtk))
             # Keep a reference to the PhotoImage to prevent it from being garbage collected
             # This is done on the main thread via the lambda
             controller.after(0, lambda: setattr(video_label, 'imgtk', imgtk))
        else:
             # If video_label is gone, stop the thread
             print("[DEBUG - Capture Logic] video_label no longer exists, stopping capture thread.") # Debug print
             stop_event.set() # Signal to stop
             break # Exit the loop


        # Small delay to avoid high CPU usage
        time.sleep(0.01)

    # --- Cleanup after the loop stops ---
    print("[DEBUG - Capture Logic] Capture thread loop stopped.") # Debug print
    if cap and cap.isOpened():
        cap.release() # Release the camera resource
        print("[DEBUG - Capture Logic] Webcam released.") # Debug print

    # --- IMPORTANT CHANGE: DO NOT DESTROY THE WINDOW HERE ---
    # The window destruction is now handled by close_student_form_window in add_student_page.py
    # if hasattr(capture_window, 'winfo_exists') and capture_window.winfo_exists():
    #     capture_window.destroy()
    #     print("[DEBUG - Capture Logic] Capture window destroyed.") # Debug print
    # ------------------------------------------------------

    # Add a small delay to give the capture thread time to see the stop event
    # and potentially finish any pending operations before the window is fully gone.
    time.sleep(0.1)


    # Reload known faces after stopping capture
    # This ensures the latest set of faces (including newly captured ones) is used
    # Call load_known_faces_instance on the Home page via the controller
    # Schedule the reload on the main thread after a short delay
    # This delay gives the capture thread a moment to finish saving the last image
    # and ensures the window is closed before trying to reload faces.
    # Check if Home page exists before scheduling reload
    # Pass the known_faces_dir and db_path to load_known_faces_instance
    if "Home" in controller.pages and hasattr(controller.pages["Home"], 'load_known_faces_instance'):
         print("[DEBUG - Capture Logic] Scheduling known faces reload after stopping capture.") # Debug print
         # Access db_path from the controller instance
         controller.after(500, lambda: controller.pages["Home"].load_known_faces_instance(known_faces_dir, controller.db_path))
    print("[DEBUG - Capture Logic] process_capture_frames thread finished.") # Debug print


# Modified to accept known_faces_dir
def manual_capture(cap, student_id, capture_count_label, controller, known_faces_dir):
    """
    Captures a single image frame, detects faces, saves the first detected face,
    and updates the count label. Called when the "Capture Image" button is pressed.
    Accepts the absolute path to the known faces directory.
    """
    # --- Added Debug Print for received student_id and known_faces_dir ---
    print(f"[DEBUG - Capture Logic] manual_capture called for student ID: {student_id}, Known Faces Dir: {known_faces_dir}")
    # --------------------------------------------------------------------

    if cap is None or not cap.isOpened():
        print("[DEBUG - Capture Logic] Camera is not open for manual capture.") # Debug print
        # Check if controller (main window) still exists before showing message
        if hasattr(controller, 'winfo_exists') and controller.winfo_exists():
             messagebox.showwarning("Capture Error", "Camera is not started.", parent=controller)
        return

    # Ensure student_id is valid before attempting to save
    if student_id is None or not student_id.strip():
        print("[DEBUG - Capture Logic] Cannot save image: Invalid or empty student_id.")
        # Check if controller (main window) still exists before showing message
        if hasattr(controller, 'winfo_exists') and controller.winfo_exists():
             messagebox.showwarning("Capture Error", "Invalid Student ID. Cannot save image.", parent=controller)
        return # Exit if student_id is invalid

    # Construct the directory path for the student's images using the provided known_faces_dir
    student_face_dir = os.path.join(known_faces_dir, student_id)
    os.makedirs(student_face_dir, exist_ok=True) # Ensure directory exists

    print(f"[DEBUG - Capture Logic] Image save directory for manual capture: {student_face_dir}") # Debug print


    ret, frame = cap.read()
    if not ret:
        print("[DEBUG - Capture Logic] Failed to read frame for manual capture.") # Debug print
        # Check if controller (main window) still exists before showing message
        if hasattr(controller, 'winfo_exists') and controller.winfo_exists():
             messagebox.showerror("Camera Error", "Failed to capture image.", parent=controller)
        return

    # Convert the frame from BGR (OpenCV default) to RGB (face_recognition uses RGB)
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    # Find all face locations in the current frame
    face_locations = face_recognition.face_locations(rgb_frame)

    if face_locations:
        # Assume the first face found is the one we want
        top, right, bottom, left = face_locations[0]

        # Crop the face from the frame
        face_image = frame[top:bottom, left:right]

        # Resize the face image to a consistent size (optional but good for consistency)
        # Choose a reasonable size, e.g., 150x150 pixels
        resized_face = cv2.resize(face_image, (150, 150))

        # Generate a unique filename using timestamp and student ID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        # Construct the full file path using the correct student_face_dir
        image_filename = f"{student_id}_{timestamp}.jpg"
        image_filepath = os.path.join(student_face_dir, image_filename)

        # IMPORTANT DEBUG PRINT: Print the exact path before saving
        print(f"[DEBUG - Capture Logic] Attempting to save image to: {image_filepath}")

        # Save the image
        try:
            cv2.imwrite(image_filepath, resized_face)
            print(f"[DEBUG - Capture Logic] Saved image successfully: {image_filepath}")

            # Update the image count label (needs reference to the label)
            # The label reference is passed from add_student_page.py
            # Check if capture_count_label exists before updating
            if capture_count_label and hasattr(capture_count_label, 'winfo_exists') and capture_count_label.winfo_exists():
                 current_count_text = capture_count_label.cget("text")
                 try:
                      current_count = int(current_count_text.split(": ")[1])
                      # Update the label on the main thread using controller.after
                      controller.after(0, lambda: capture_count_label.config(text=f"Images Captured: {current_count + 1}"))
                 except (ValueError, IndexError):
                      # Update the label on the main thread using controller.after
                      controller.after(0, lambda: capture_count_label.config(text="Images Captured: 1")) # Reset if format is wrong
                 print(f"[DEBUG - Capture Logic] Updated image count label.") # Debug print
            else:
                 print("[DEBUG - Capture Logic] capture_count_label no longer exists, skipping update.")


        except Exception as e:
            print(f"[DEBUG - Capture Logic] Error saving image {image_filepath}: {e}")
            # Check if controller (main window) still exists before showing message
            if hasattr(controller, 'winfo_exists') and controller.winfo_exists():
                 messagebox.showerror("Save Error", f"Could not save image: {e}", parent=controller)
            return # Exit on save error

    else:
        print("[DEBUG - Capture Logic] No face detected in frame for manual capture.")
        # Check if controller (main window) still exists before showing message
        if hasattr(controller, 'winfo_exists') and controller.winfo_exists():
             messagebox.showwarning("No Face Detected", "No face found in the current frame. Please position your face clearly in front of the camera.", parent=controller)

# --- Renamed and modified stop_capture_multiple to stop_capture_thread ---
# This function now ONLY stops the thread and releases the camera, it does NOT destroy the window.
# It no longer needs student_id, image_count, or capture_window as arguments.
# It also no longer triggers known faces reload; that's handled by add_student_page.py after the window is closed.
def stop_capture_thread(stop_event, cap):
    """
    Signals the capture thread to stop and releases the camera.
    Does NOT destroy the window.
    """
    print("[DEBUG - Capture Logic] stop_capture_thread called.")
    # Signal the capture thread to stop
    stop_event.set()

    # Release the camera resource
    if cap and cap.isOpened():
        cap.release()
        print("[DEBUG - Capture Logic] Webcam released in stop_capture_thread.")
    # Note: We don't set cap = None here, as the calling function in add_student_page.py
    # needs to do that after this function returns and the thread potentially joins.

    # Add a small delay to give the capture thread time to see the stop event
    time.sleep(0.1)
    print("[DEBUG - Capture Logic] stop_capture_thread finished.")
# -----------------------------------------------------------------------
