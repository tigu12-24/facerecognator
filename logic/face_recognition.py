# logic/face_recognition.py
# This module contains the core functions for loading, saving, and potentially
# processing face encodings for recognition.
# It is refactored to accept data paths externally and includes enhanced error handling.

import os
import sys
import pickle
import face_recognition # The face_recognition library itself
import numpy as np # For handling arrays (like encodings)
import cv2 # Needed for reading images to process them
import shutil # Needed if we process images here (e.g., for encoding generation)

# Import necessary functions from other modules
# We need get_student_name_from_db to associate IDs with names during loading/processing
# This function now requires the db_path, which load_known_faces will need to receive.
from db.database import get_student_name_from_db


# --- Configuration and Paths ---
# Removed base_path, KNOWN_FACES_DIR, DATABASE_DIR, PICKLE_ENCODINGS_FILE, PICKLE_IDS_FILE
# These paths will be passed to the functions that need them.


# --- Face Recognition Core Functions ---

# Modified to accept known_faces_dir and db_path
def load_known_faces(known_faces_dir, db_path):
    """
    Loads known face encodings and their corresponding student IDs.
    Attempts to load from pickle cache first. If cache is not found,
    appears outdated (based on student directories), or is corrupted,
    it rebuilds the cache by scanning the known_faces_dir.
    Accepts the absolute path to the known faces directory and the database path.
    """
    known_face_encodings = []
    known_ids = []

    # Define pickle file paths within the known_faces_dir
    # Using known_faces_dir as the base for cache, as it's the data root
    pickle_cache_dir = os.path.join(known_faces_dir, "cache")
    pickle_encodings_file = os.path.join(pickle_cache_dir, 'known_face_encodings.pkl')
    pickle_ids_file = os.path.join(pickle_cache_dir, 'known_ids.pkl')

    print(f"[DEBUG - FaceRec] Attempting to load known faces from pickle cache in: {pickle_cache_dir}")

    # Check if pickle cache files exist
    if os.path.exists(pickle_encodings_file) and os.path.exists(pickle_ids_file):
        try:
            with open(pickle_encodings_file, 'rb') as f:
                loaded_encodings = pickle.load(f)
            with open(pickle_ids_file, 'rb') as f:
                loaded_ids = pickle.load(f)

            # Basic validation: ensure lists are not empty and have same length
            if loaded_encodings and loaded_ids and len(loaded_encodings) == len(loaded_ids):
                # Also, check if the number of student directories matches the loaded IDs
                # This helps detect if new students were added directly to disk without rebuilding cache
                current_student_dirs = [d for d in os.listdir(known_faces_dir) if os.path.isdir(os.path.join(known_faces_dir, d)) and d != "cache"]
                if len(loaded_ids) == len(current_student_dirs) or not current_student_dirs: # If no dirs, then 0 students, cache is valid
                    known_face_encodings = loaded_encodings
                    known_ids = loaded_ids
                    print(f"[DEBUG - FaceRec] Successfully loaded {len(known_ids)} known faces from pickle cache.")
                    return known_face_encodings, known_ids
                else:
                    print(f"[DEBUG - FaceRec] Pickle cache might be outdated. Mismatched student count: cache has {len(loaded_ids)}, dirs have {len(current_student_dirs)}. Rebuilding cache.")
            else:
                print("[DEBUG - FaceRec] Pickle cache files are empty or corrupted. Rebuilding cache.")

        except Exception as e:
            print(f"[DEBUG - FaceRec] Error loading pickle cache: {e}. Rebuilding cache.")
            # Delete corrupted cache files to force rebuild
            if os.path.exists(pickle_encodings_file):
                os.remove(pickle_encodings_file)
            if os.path.exists(pickle_ids_file):
                os.remove(pickle_ids_file)

    print("[DEBUG - FaceRec] Rebuilding known faces cache by scanning directories...")

    # If cache not found, outdated, or corrupted, rebuild it
    for student_id_dir in os.listdir(known_faces_dir):
        # Exclude the "cache" directory itself
        if student_id_dir == "cache":
            continue

        student_dir_path = os.path.join(known_faces_dir, student_id_dir)
        if os.path.isdir(student_dir_path):
            # Check if this student_id exists in the database
            # This helps ensure only valid student IDs (from DB) are recognized
            student_name_from_db = get_student_name_from_db(db_path, student_id_dir) # Pass db_path
            if student_name_from_db:
                print(f"[DEBUG - FaceRec] Processing images for student: {student_id_dir}")
                for filename in os.listdir(student_dir_path):
                    if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
                        image_path = os.path.join(student_dir_path, filename)
                        try:
                            # Load image using face_recognition (which uses Pillow and numpy)
                            # face_recognition.load_image_file returns a numpy array
                            image = face_recognition.load_image_file(image_path)
                            # Get face encodings from the image
                            encodings = face_recognition.face_encodings(image)

                            if encodings:
                                # For simplicity, take the first face found in the image
                                known_face_encodings.append(encodings[0])
                                known_ids.append(student_id_dir) # Use the directory name as the student ID
                                print(f"[DEBUG - FaceRec] Added encoding for {student_id_dir} from {filename}")
                            else:
                                print(f"[DEBUG - FaceRec] No face found in image: {image_path}. Skipping.")
                        except Exception as e:
                            print(f"[DEBUG - FaceRec] Error processing image {image_path}: {e}. Skipping.")
            else:
                print(f"[DEBUG - FaceRec] Skipping directory {student_id_dir}: No corresponding student found in the database.")


    # Save the newly built cache
    save_known_faces_to_pickle_cache(known_face_encodings, known_ids, pickle_cache_dir)

    print(f"[DEBUG - FaceRec] Finished loading/rebuilding. Total known faces: {len(known_ids)}")
    return known_face_encodings, known_ids


# New function to save known face encodings and IDs to pickle files
def save_known_faces_to_pickle_cache(known_encodings, known_ids, database_dir):
    """
    Saves known face encodings and their corresponding IDs to pickle files
    in the specified database directory.
    Returns True on success, False on failure.
    """
    # Define pickle file paths using the provided database_dir (which is the pickle_cache_dir)
    pickle_encodings_file = os.path.join(database_dir, 'known_face_encodings.pkl')
    pickle_ids_file = os.path.join(database_dir, 'known_ids.pkl')

    try:
        # Ensure the cache directory exists before saving
        os.makedirs(database_dir, exist_ok=True)

        print(f"[DEBUG - FaceRec] Saving known faces to pickle cache in {database_dir}...")
        with open(pickle_encodings_file, 'wb') as f:
            pickle.dump(known_encodings, f)
        with open(pickle_ids_file, 'wb') as f:
            pickle.dump(known_ids, f)
        print("[DEBUG - FaceRec] Pickle cache saved successfully.")
        return True # Indicate success
    except Exception as e:
        print(f"[DEBUG - FaceRec] Error saving pickle cache: {e}")
        return False # Indicate failure

# Note: The face recognition comparison logic (comparing a live face encoding
# with known encodings) is likely handled in ui/home_page.py, where the
# camera feed is processed. That part seems to be working if it recognizes
# the first student. The issue was in loading *all* known faces.
# The get_student_name_from_db function imported from db/database.py
