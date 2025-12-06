# hooks/hook-face_recognition.py
# This hook tells PyInstaller to include the data files from the face_recognition_models package.

# Import the necessary function from PyInstaller's hook utilities
from PyInstaller.utils.hooks import collect_data_files

# Collect all data files from the 'face_recognition_models' package.
# This package contains the dlib model files like shape_predictor_68_face_landmarks.dat
# PyInstaller will find the installed location of this package and copy its 'data' files.
datas = collect_data_files('face_recognition_models')

# Optional: You can add debug prints here to see what files are being collected during the build
# print(f"PyInstaller Hook: Collected {len(datas)} data files for face_recognition_models.")
# for src, dest in datas:
#     print(f"  Including data: {src} -> {dest}")

# The 'datas' variable is a list of (source_path, destination_folder_in_bundle) tuples
# that PyInstaller will use to include the data files.
